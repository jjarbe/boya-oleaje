/*
 ******************************************************************************
 * @file    main.cpp (estación)
 * @author  Juan José Giraldo Arbeláez
 * @brief   Puente entre la boya y el PC, con alerta visual y sonora
 ******************************************************************************
 *
 * DESCRIPCIÓN GENERAL
 * La estación está en tierra, conectada por USB al PC. Recibe por radio los
 * paquetes de la boya y los entrega al PC como líneas de texto. En sentido
 * contrario recibe el nivel de alerta, que muestra con un banderín (servo) y un
 * buzzer, y los comandos para la boya, que entrega en el acuse (ACK) del NRF24.
 *
 * ─── Conexiones (detalle en docs/conexiones.md) ─────────────────────────────
 *  VSPI  18, 19, 23, CSN 5, CE 4   NRF24L01+PA+LNA
 *  PWM   13                        servo SG92R (banderín)
 *  PWM   27                        buzzer pasivo
 *  USB   115200 baudios            PC (docs/protocolo.md)
 *
 * ─── Niveles de alerta ──────────────────────────────────────────────────────
 *  0 sin datos · 1 verde · 2 amarillo · 3 rojo
 *  El nivel lo calcula la app con Hm0 y los umbrales H1 y H2.
 *
 * ─── Falla segura ───────────────────────────────────────────────────────────
 *  Si deja de oír a la boya (TIMEOUT_BOYA_MS) o al PC (TIMEOUT_PC_MS), pasa al
 *  nivel 0: un banderín en verde sin datos sería una alerta falsa de calma.
 *
 * ─── Ajustes ────────────────────────────────────────────────────────────────
 *  Los ángulos del servo y los tonos del buzzer se cambian desde la app y se
 *  guardan en la memoria no volátil (NVS): sobreviven a un reinicio.
 ******************************************************************************
 */

#include <Arduino.h>
#include <SPI.h>
#include <RF24.h>
#include <Preferences.h>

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
static uint32_t duracionPitidoMs = BUZZER_PITIDO_MS;  // del pitido en curso (normal o de prueba)
static bool pitando = false;

// Ajustes (valores de fábrica en config.h; los de la NVS mandan)
static int anguloNivel[4];
static int tonoNivel[4];
static uint32_t pitidoMs = BUZZER_PITIDO_MS;
static uint32_t cadaMs = BUZZER_CADA_MS;
static int nivelPrueba = -1;  // >= 0: nivel de prueba (Q), se aplica aunque la boya no transmita
static uint32_t nivelPruebaHastaMs = 0;
static int servoPrueba = -1;  // >= 0: ángulo de calibración en curso
static uint32_t servoPruebaDesdeMs = 0;
static Preferences prefs;

static String lineaSerie;

// ---------------------------------------------------------------- Actuadores
// Ángulo (0–180°) -> ancho de pulso (us) -> ciclo útil de 16 bits. El servo espera
// un pulso cada 20 ms (50 Hz), por eso se divide entre 20000 us.
static void moverServo(int angulo) {
  angulo = constrain(angulo, 0, 180);
  uint32_t pulso = map(angulo, 0, 180, SERVO_PULSO_MIN_US, SERVO_PULSO_MAX_US);
  uint32_t duty = (uint32_t)((uint64_t)pulso * 65535ULL / 20000ULL);  // 50 Hz, 16 bits
  ledcWrite(LEDC_CANAL_SERVO, duty);
}

// Mueve el banderín solo cuando el nivel cambia.
static void aplicarNivel(int nivel) {
  if (nivel == nivelAplicado) return;
  nivelAplicado = nivel;
  if (servoPrueba < 0) moverServo(anguloNivel[nivel]);  // en calibración manda la posición de prueba
  Serial.printf("I,nivel aplicado %d\n", nivel);
}

// Termina la calibración y devuelve el banderín al ángulo del nivel vigente.
static void terminarServoPrueba() {
  servoPrueba = -1;
  moverServo(anguloNivel[nivelAplicado < 0 ? 0 : nivelAplicado]);
}

// La posición de prueba caduca sola, por si se cierra la app a mitad de calibración.
static void atenderServoPrueba() {
  if (servoPrueba >= 0 && millis() - servoPruebaDesdeMs >= SERVO_PRUEBA_MS) {
    terminarServoPrueba();
    Serial.println("I,fin de la posicion de prueba del servo");
  }
}

// Arranca un pitido; atenderBuzzer() lo apaga al cumplirse ms, sin usar delay().
static void pitar(int hz, uint32_t ms) {
  ledcWriteTone(LEDC_CANAL_BUZZER, hz);
  ultimoPitidoMs = millis();
  duracionPitidoMs = ms;
  pitando = true;
}

// Pitidos periódicos con el tono del nivel aplicado.
static void atenderBuzzer() {
  int tono = nivelAplicado <= 0 ? 0 : tonoNivel[nivelAplicado];  // nivel 0: silencio
  uint32_t ahora = millis();
  if (pitando && ahora - ultimoPitidoMs >= duracionPitidoMs) {
    ledcWriteTone(LEDC_CANAL_BUZZER, 0);
    pitando = false;
  }
  if (!pitando && tono > 0 && ahora - ultimoPitidoMs >= cadaMs) pitar(tono, pitidoMs);
}

// ---------------------------------------------------------------- Ajustes (NVS)
// 0 = silencio; si no, dentro de los límites de config.h.
static bool tonoValido(long hz) { return hz == 0 || (hz >= TONO_MIN_HZ && hz <= TONO_MAX_HZ); }

// Lee los ajustes guardados y descarta los que estén fuera de rango.
static void cargarAjustes() {
  prefs.begin("estacion", true);  // solo lectura; si no existe se usan los de fábrica
  char k[4];
  for (int i = 0; i < 4; i++) {
    snprintf(k, sizeof(k), "a%d", i);
    anguloNivel[i] = constrain(prefs.getInt(k, ANGULO_NIVEL[i]), 0, 180);
    snprintf(k, sizeof(k), "t%d", i);
    int t = prefs.getInt(k, TONO_NIVEL_HZ[i]);
    tonoNivel[i] = (i > 0 && tonoValido(t)) ? t : (i > 0 ? TONO_NIVEL_HZ[i] : 0);
  }
  pitidoMs = prefs.getUInt("pit", BUZZER_PITIDO_MS);
  cadaMs = prefs.getUInt("cada", BUZZER_CADA_MS);
  prefs.end();
  if (pitidoMs < PITIDO_MIN_MS || pitidoMs > PITIDO_MAX_MS || cadaMs < CADA_MIN_MS || cadaMs > CADA_MAX_MS ||
      pitidoMs >= cadaMs) {
    pitidoMs = BUZZER_PITIDO_MS;
    cadaMs = BUZZER_CADA_MS;
  }
}

// Claves de la NVS: a0..a3 ángulos, t0..t3 tonos, pit y cada en ms.
static void guardarAjustes() {
  prefs.begin("estacion", false);
  char k[4];
  for (int i = 0; i < 4; i++) {
    snprintf(k, sizeof(k), "a%d", i);
    prefs.putInt(k, anguloNivel[i]);
    snprintf(k, sizeof(k), "t%d", i);
    prefs.putInt(k, tonoNivel[i]);
  }
  prefs.putUInt("pit", pitidoMs);
  prefs.putUInt("cada", cadaMs);
  prefs.end();
}

// Informa al PC los ajustes vigentes: K,a0,a1,a2,a3,t1,t2,t3,cada_ms,pitido_ms
static void reportarAjustes() {
  Serial.printf("K,%d,%d,%d,%d,%d,%d,%d,%lu,%lu\n", anguloNivel[0], anguloNivel[1], anguloNivel[2],
                anguloNivel[3], tonoNivel[1], tonoNivel[2], tonoNivel[3], (unsigned long)cadaMs,
                (unsigned long)pitidoMs);
}

// Lee hasta max enteros separados por coma después de "X,". Devuelve cuántos leyó.
static int leerEnteros(const String &l, long *v, int max) {
  int n = 0, i = 2;
  while (n < max && i <= (int)l.length()) {
    int j = l.indexOf(',', i);
    if (j < 0) j = l.length();
    String campo = l.substring(i, j);
    campo.trim();
    if (campo.length() == 0) return -1;
    for (unsigned c = 0; c < campo.length(); c++)
      if (!isDigit(campo[c]) && !(c == 0 && campo[c] == '-')) return -1;
    v[n++] = campo.toInt();
    i = j + 1;
  }
  return (i <= (int)l.length()) ? -1 : n;  // sobran campos
}

// ---------------------------------------------------------------- Radio
// Deja el comando listo para viajar en el ACK del próximo paquete de la boya. Se
// repite en cada paquete hasta que la boya lo confirma en su estado.
static void cargarAckPendiente() {
  if (pendiente.id == 0) return;
  radio.flush_tx();
  radio.writeAckPayload(1, &pendiente, sizeof(pendiente));
}

// Cuenta recibidos y perdidos con los saltos del número de secuencia. La resta en
// uint16_t funciona también cuando el contador pasa de 65535 a 0.
static void contarSeq(uint16_t seq) {
  if (ultimoSeq >= 0) {
    uint16_t salto = (uint16_t)(seq - (uint16_t)ultimoSeq);
    if (salto > 1 && salto < 1000) perdidos += salto - 1;  // saltos enormes = reinicio de la boya
  }
  ultimoSeq = seq;
  recibidos++;
  ultimoPaqueteMs = millis();
}

// Vacía la cola del NRF24 y reenvía cada paquete al PC: muestras (M) y estado (E).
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
// Líneas del PC (docs/protocolo.md):
//   N,<nivel>   C,<id>,<codigo>,<valor>   K   A,a0,a1,a2,a3   P,angulo
//   B,t1,t2,t3,cada_ms,pitido_ms   T,hz,ms
// Todo valor se valida antes de aplicarlo; si no sirve, se responde con una línea I
// y no se cambia nada.
static void procesarLinea(const String &l) {
  long v[5];
  if (l == "K") {
    reportarAjustes();
  } else if (l.startsWith("A,")) {
    bool ok = leerEnteros(l, v, 4) == 4;
    for (int i = 0; ok && i < 4; i++) ok = v[i] >= 0 && v[i] <= 180;
    if (!ok) { Serial.println("I,angulos rechazados (4 valores de 0 a 180)"); return; }
    for (int i = 0; i < 4; i++) anguloNivel[i] = v[i];
    guardarAjustes();
    if (servoPrueba < 0) moverServo(anguloNivel[nivelAplicado < 0 ? 0 : nivelAplicado]);
    Serial.println("I,angulos del servo guardados");
    reportarAjustes();
  } else if (l.startsWith("P,")) {
    if (leerEnteros(l, v, 1) != 1 || v[0] > 180) { Serial.println("I,posicion rechazada (0 a 180; -1 termina)"); return; }
    if (v[0] < 0) { terminarServoPrueba(); return; }
    servoPrueba = v[0];
    servoPruebaDesdeMs = millis();
    moverServo(servoPrueba);
  } else if (l.startsWith("B,")) {
    bool ok = leerEnteros(l, v, 5) == 5 && tonoValido(v[0]) && tonoValido(v[1]) && tonoValido(v[2]) &&
              v[3] >= CADA_MIN_MS && v[3] <= CADA_MAX_MS && v[4] >= PITIDO_MIN_MS && v[4] <= PITIDO_MAX_MS &&
              v[4] < v[3];
    if (!ok) { Serial.println("I,buzzer rechazado (tonos 0 o 50-10000 Hz; pitido 20-5000 ms y menor que el intervalo)"); return; }
    for (int i = 0; i < 3; i++) tonoNivel[i + 1] = v[i];
    cadaMs = v[3];
    pitidoMs = v[4];
    guardarAjustes();
    Serial.println("I,ajustes del buzzer guardados");
    reportarAjustes();
  } else if (l.startsWith("T,")) {
    if (leerEnteros(l, v, 2) != 2 || v[0] < TONO_MIN_HZ || v[0] > TONO_MAX_HZ || v[1] < PITIDO_MIN_MS ||
        v[1] > PITIDO_MAX_MS) { Serial.println("I,tono de prueba rechazado"); return; }
    pitar(v[0], v[1]);
  } else if (l.startsWith("Q,")) {
    if (leerEnteros(l, v, 2) != 2 || v[0] > 3 || v[1] < 1 || v[1] > NIVEL_PRUEBA_MAX_S) {
      Serial.println("I,prueba de nivel rechazada (nivel 0-3 o -1; 1 a 60 s)");
      return;
    }
    if (v[0] < 0) { nivelPrueba = -1; Serial.println("I,prueba de nivel terminada"); return; }
    nivelPrueba = v[0];
    nivelPruebaHastaMs = millis() + (uint32_t)v[1] * 1000;
    Serial.printf("I,prueba de nivel %d durante %ld s\n", nivelPrueba, v[1]);
  } else if (l.startsWith("N,")) {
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

// Arma líneas carácter a carácter, sin bloquear. El límite de 64 protege la memoria.
static void leerSerie() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n') { lineaSerie.trim(); procesarLinea(lineaSerie); lineaSerie = ""; }
    else if (lineaSerie.length() < 64) lineaSerie += ch;
  }
}

// ---------------------------------------------------------------- setup / loop
// El servo arranca en "sin datos" antes de iniciar la radio.
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.printf("I,estacion firmware %s\n", VERSION_FIRMWARE);

  ledcSetup(LEDC_CANAL_SERVO, 50, 16);
  ledcAttachPin(PIN_SERVO, LEDC_CANAL_SERVO);
  ledcSetup(LEDC_CANAL_BUZZER, 2000, 8);
  ledcAttachPin(PIN_BUZZER, LEDC_CANAL_BUZZER);
  ledcWriteTone(LEDC_CANAL_BUZZER, 0);
  cargarAjustes();
  aplicarNivel(0);
  reportarAjustes();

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

// Ciclo principal, sin delay(): serie, radio, nivel de alerta y reporte del enlace.
void loop() {
  leerSerie();
  leerRadio();

  uint32_t ahora = millis();
  bool boyaViva = ultimoPaqueteMs != 0 && ahora - ultimoPaqueteMs < TIMEOUT_BOYA_MS;
  bool pcVivo = ultimoNivelMs != 0 && ahora - ultimoNivelMs < TIMEOUT_PC_MS;
  if (nivelPrueba >= 0 && (int32_t)(ahora - nivelPruebaHastaMs) >= 0) {
    nivelPrueba = -1;
    Serial.println("I,prueba de nivel terminada");
  }
  // La prueba (Q) manda sobre la falla segura: sirve para revisar servo y buzzer sin la boya.
  aplicarNivel(nivelPrueba >= 0 ? nivelPrueba : ((boyaViva && pcVivo) ? nivelPc : 0));
  atenderServoPrueba();
  atenderBuzzer();

  // Estado del enlace cada segundo (línea L).
  if (ahora - ultimoReporteMs >= 1000) {
    ultimoReporteMs = ahora;
    Serial.printf("L,%lu,%lu,%lu\n", (unsigned long)recibidos, (unsigned long)perdidos,
                  (unsigned long)(ultimoPaqueteMs ? ahora - ultimoPaqueteMs : 0));
  }
}
