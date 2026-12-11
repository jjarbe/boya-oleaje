// Firmware de la estación en tierra (opción C, híbrida).
//
// - Recibe por NRF24 los paquetes de la boya y los reenvía al PC por USB como
//   líneas de texto (docs/protocolo.md).
// - Recibe del PC el nivel de alerta y mueve el servo (banderín) y el buzzer.
// - Recibe del PC comandos para la boya y se los entrega en el ACK del NRF24.
// - Falla segura: sin datos de la boya o sin nivel del PC -> nivel 0.

#include <Arduino.h>
#include <SPI.h>
#include <RF24.h>

#include "config.h"
#include "protocolo.h"

static RF24 radio(PIN_NRF_CE, PIN_NRF_CSN);
static bool radioOk = false;

// Enlace
static uint32_t recibidos = 0, perdidos = 0;
static int32_t ultimoSeq = -1;
static uint32_t ultimoPaqueteMs = 0;
static uint32_t ultimoReporteMs = 0;

// Comando pendiente para la boya
static Comando pendiente{PAQ_COMANDO, 0, CMD_NINGUNO, 0};

// Alerta
static int nivelPc = 0;          // último nivel recibido del PC
static uint32_t ultimoNivelMs = 0;
static int nivelAplicado = -1;
static uint32_t ultimoPitidoMs = 0;
static bool pitando = false;

static String lineaSerie;

// ---------------------------------------------------------------- Actuadores
static void moverServo(int angulo) {
  angulo = constrain(angulo, 0, 180);
  uint32_t pulso = map(angulo, 0, 180, SERVO_PULSO_MIN_US, SERVO_PULSO_MAX_US);
  uint32_t duty = (uint32_t)((uint64_t)pulso * 65535ULL / 20000ULL);  // 50 Hz, 16 bits
  ledcWrite(LEDC_CANAL_SERVO, duty);
}

static void aplicarNivel(int nivel) {
  if (nivel == nivelAplicado) return;
  nivelAplicado = nivel;
  moverServo(ANGULO_NIVEL[nivel]);
  Serial.printf("I,nivel aplicado %d\n", nivel);
}

static void atenderBuzzer() {
  int tono = TONO_NIVEL_HZ[nivelAplicado < 0 ? 0 : nivelAplicado];
  uint32_t ahora = millis();
  if (pitando && ahora - ultimoPitidoMs >= BUZZER_PITIDO_MS) {
    ledcWriteTone(LEDC_CANAL_BUZZER, 0);
    pitando = false;
  }
  if (!pitando && tono > 0 && ahora - ultimoPitidoMs >= BUZZER_CADA_MS) {
    ledcWriteTone(LEDC_CANAL_BUZZER, tono);
    ultimoPitidoMs = ahora;
    pitando = true;
  }
}

// ---------------------------------------------------------------- Radio
static void cargarAckPendiente() {
  if (pendiente.id == 0) return;
  radio.flush_tx();
  radio.writeAckPayload(1, &pendiente, sizeof(pendiente));
}

static void contarSeq(uint16_t seq) {
  if (ultimoSeq >= 0) {
    uint16_t salto = (uint16_t)(seq - (uint16_t)ultimoSeq);
    if (salto > 1 && salto < 1000) perdidos += salto - 1;  // saltos enormes = reinicio de la boya
  }
  ultimoSeq = seq;
  recibidos++;
  ultimoPaqueteMs = millis();
}

static void leerRadio() {
  uint8_t tubo;
  while (radioOk && radio.available(&tubo)) {
    uint8_t n = radio.getDynamicPayloadSize();
    uint8_t buf[32];
    if (n == 0 || n > 32) { radio.flush_rx(); continue; }
    radio.read(buf, n);
    cargarAckPendiente();  // el ACK de este paquete ya salió; se recarga para el siguiente

    if (buf[0] == PAQ_MUESTRA && n == sizeof(PaqueteMuestra)) {
      PaqueteMuestra p;
      memcpy(&p, buf, sizeof(p));
      contarSeq(p.seq);
      Serial.printf("M,%u,%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d\n", p.seq, (unsigned long)p.t_ms, p.acc[0], p.acc[1],
                    p.acc[2], p.gir[0], p.gir[1], p.gir[2], p.mag[0], p.mag[1], p.mag[2]);
    } else if (buf[0] == PAQ_ESTADO && n == sizeof(PaqueteEstado)) {
      PaqueteEstado e;
      memcpy(&e, buf, sizeof(e));
      contarSeq(e.seq);
      if (pendiente.id != 0 && e.ultimo_cmd == pendiente.id) {
        Serial.printf("I,comando %u confirmado por la boya\n", pendiente.id);
        pendiente.id = 0;
        radio.flush_tx();
      }
      Serial.printf("E,%u,%lu,%u,%u,%u,%u,%u\n", e.seq, (unsigned long)e.hora_unix, e.vbat_mv, e.banderas,
                    e.fs_hz, e.rafaga, e.ultimo_cmd);
    }
  }
}

// ---------------------------------------------------------------- Puerto USB
// Líneas del PC:  N,<nivel>   |   C,<id>,<codigo>,<valor>
static void procesarLinea(const String &l) {
  if (l.startsWith("N,")) {
    int nivel = l.substring(2).toInt();
    if (nivel >= 0 && nivel <= 3) { nivelPc = nivel; ultimoNivelMs = millis(); }
  } else if (l.startsWith("C,")) {
    int a = l.indexOf(',', 2), b = l.indexOf(',', a + 1);
    if (a > 0 && b > 0) {
      pendiente.tipo = PAQ_COMANDO;
      pendiente.id = (uint8_t)l.substring(2, a).toInt();
      pendiente.codigo = (uint8_t)l.substring(a + 1, b).toInt();
      pendiente.valor = (int32_t)l.substring(b + 1).toInt();
      cargarAckPendiente();
      Serial.printf("I,comando %u en espera del siguiente paquete de la boya\n", pendiente.id);
    }
  }
}

static void leerSerie() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n') { lineaSerie.trim(); procesarLinea(lineaSerie); lineaSerie = ""; }
    else if (lineaSerie.length() < 64) lineaSerie += ch;
  }
}

// ---------------------------------------------------------------- setup / loop
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.printf("I,estacion firmware %s\n", VERSION_FIRMWARE);

  ledcSetup(LEDC_CANAL_SERVO, 50, 16);
  ledcAttachPin(PIN_SERVO, LEDC_CANAL_SERVO);
  ledcSetup(LEDC_CANAL_BUZZER, 2000, 8);
  ledcAttachPin(PIN_BUZZER, LEDC_CANAL_BUZZER);
  ledcWriteTone(LEDC_CANAL_BUZZER, 0);
  aplicarNivel(0);

  SPI.begin(PIN_NRF_SCK, PIN_NRF_MISO, PIN_NRF_MOSI, PIN_NRF_CSN);
  radioOk = radio.begin(&SPI) && radio.isChipConnected();
  if (radioOk) {
    radio.setChannel(NRF_CANAL);
    radio.setDataRate(RF24_250KBPS);
    radio.setPALevel(NRF_POTENCIA);
    radio.enableDynamicPayloads();
    radio.enableAckPayload();
    radio.openReadingPipe(1, (const uint8_t *)NRF_DIRECCION);
    radio.startListening();
  }
  Serial.printf("I,radio %s\n", radioOk ? "OK" : "FALLA");
}

void loop() {
  leerSerie();
  leerRadio();

  uint32_t ahora = millis();
  bool boyaViva = ultimoPaqueteMs != 0 && ahora - ultimoPaqueteMs < TIMEOUT_BOYA_MS;
  bool pcVivo = ultimoNivelMs != 0 && ahora - ultimoNivelMs < TIMEOUT_PC_MS;
  aplicarNivel((boyaViva && pcVivo) ? nivelPc : 0);
  atenderBuzzer();

  if (ahora - ultimoReporteMs >= 1000) {
    ultimoReporteMs = ahora;
    Serial.printf("L,%lu,%lu,%lu\n", (unsigned long)recibidos, (unsigned long)perdidos,
                  (unsigned long)(ultimoPaqueteMs ? ahora - ultimoPaqueteMs : 0));
  }
}
