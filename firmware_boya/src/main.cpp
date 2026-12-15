// Firmware de la boya (opción C, híbrida).
//
// La boya solo adquiere: lee la IMU a frecuencia fija, guarda cada muestra en
// la microSD y la envía por NRF24 a la estación. El procesamiento (fusión de
// orientación, espectros, Hm0, Tp, θ) se hace en la app de Python.
//
// WiFi propio (punto de acceso) solo para mantenimiento: estado, descarga de
// los CSV y actualización del firmware por OTA, sin abrir el casco.
//
// Por el puerto USB la boya habla el MISMO protocolo de líneas que la estación
// (ver docs/protocolo.md), así que la app puede conectarse directo a la boya
// en el banco de pruebas.

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoOTA.h>
#include <Preferences.h>
#include <RF24.h>
#include <ThreeWire.h>
#include <RtcDS1302.h>

#include "config.h"
#include "protocolo.h"
#include "imu_mpu9250.h"
#include "mag_qmc5883p.h"

// ---------------------------------------------------------------- Objetos
static ImuMpu9250 imu;
static MagQmc5883p magExt;  // GY-273; si responde, sus datos remplazan al AK8963
static SPIClass spiNrf(HSPI);
static RF24 radio(PIN_NRF_CE, PIN_NRF_CSN);
static ThreeWire cablesRtc(PIN_RTC_IO, PIN_RTC_SCLK, PIN_RTC_CE);
static RtcDS1302<ThreeWire> rtc(cablesRtc);
static WebServer web(80);
static Preferences prefs;

// ---------------------------------------------------------------- Estado
static bool sdOk = false, rtcOk = false, radioOk = false;
static uint32_t fallasRadio = 0;  // envíos sin acuse (sin estación o radio fallando)
static uint8_t fsHz = FS_HZ_DEFECTO;
static uint16_t numRafaga = 0;
static bool enRafaga = false;
static uint32_t duracionRafagaMs = 0;
static uint32_t t0RafagaMs = 0;
static uint32_t proxMuestraUs = 0;
static uint32_t ultimoFlushMs = 0;
static File archivo;
static uint16_t seqRadio = 0;
static uint8_t ultimoCmd = 0;
static bool cmdRechazado = false;
static bool wifiActivo = false;
static uint32_t wifiHastaMs = 0;
static uint32_t ultimoLatidoMs = 0;
static bool forzarLatido = false;
static String lineaSerie;

// ---------------------------------------------------------------- Utilidades
static uint32_t horaUnix() {
  if (!rtcOk) return 0;
  RtcDateTime ahora = rtc.GetDateTime();
  return ahora.IsValid() ? ahora.Unix32Time() : 0;
}

static uint16_t leerVbatMv() {
#if PIN_VBAT >= 0
  return (uint16_t)(analogReadMilliVolts(PIN_VBAT) * FACTOR_DIVISOR_VBAT);
#else
  return 0;
#endif
}

static uint8_t banderas() {
  uint8_t b = 0;
  if (imu.ok()) b |= EST_IMU_OK;
  if (imu.magOk() || magExt.ok()) b |= EST_MAG_OK;
  if (sdOk) b |= EST_SD_OK;
  if (rtcOk) b |= EST_RELOJ_OK;
  // EST_GNSS_FIX: pendiente (fase de campo)
  if (enRafaga) b |= EST_RAFAGA;
  if (wifiActivo) b |= EST_WIFI_ACTIVO;
  if (cmdRechazado) b |= EST_CMD_RECHAZO;
  return b;
}

static void info(const String &texto) {
  Serial.print("I,");
  Serial.println(texto);
}

// El DS1302 no tiene registro de identificación. Para saber si está conectado se
// escriben dos patrones complementarios en el último byte de su RAM (31 bytes de
// uso libre, hoja de datos) y se leen de vuelta. Con la línea IO al aire la
// lectura da siempre 0x00 o 0xFF, así que no puede devolver los dos patrones.
static bool detectarRtc() {
  const uint8_t dir = DS1302RamSize - 1;
  const uint8_t original = rtc.GetMemory(dir);
  rtc.SetMemory(dir, 0xA5);
  bool ok = rtc.GetMemory(dir) == 0xA5;
  rtc.SetMemory(dir, 0x5A);
  ok = ok && rtc.GetMemory(dir) == 0x5A;
  rtc.SetMemory(dir, original);
  return ok;
}

// Solo lectura: tipo, tamaño, espacio libre y contenido de la raíz de la microSD.
static void describirSd() {
  const uint8_t tipo = SD.cardType();
  const char *nombreTipo = tipo == CARD_MMC ? "MMC" : tipo == CARD_SD ? "SDSC" : tipo == CARD_SDHC ? "SDHC" : "desconocida";
  info(String("microSD: ") + nombreTipo + ", " + (unsigned long)(SD.cardSize() >> 20) + " MB, libre " +
       (unsigned long)((SD.totalBytes() - SD.usedBytes()) >> 20) + " MB de " + (unsigned long)(SD.totalBytes() >> 20) + " MB");
  File raiz = SD.open("/");
  uint16_t n = 0;
  for (File f = raiz.openNextFile(); f; f = raiz.openNextFile()) {
    if (n < 20) info(String("microSD: ") + (f.isDirectory() ? "[carpeta] " : "") + f.name() +
                     (f.isDirectory() ? String("") : String(" ") + (unsigned long)f.size() + " B"));
    n++;
    f.close();
  }
  raiz.close();
  info(String("microSD: ") + n + " elementos en la raiz" + (n > 20 ? " (se muestran 20)" : ""));
}

// Lista las direcciones que responden en el bus I2C. Con el GY-91 se esperan
// 0x68 (MPU-9250 o MPU-6500), 0x76 o 0x77 (BMP280) y 0x0C (AK8963, solo después
// de activar el bypass en imu.iniciar()). El GY-91 de la boya 1 trae MPU-6500 [DATO];
// el GY-273 (QMC5883P) responde en 0x2C.

static void escanearI2C() {
  String s = "I2C:";
  for (uint8_t dir = 1; dir < 127; dir++) {
    Wire.beginTransmission(dir);
    if (Wire.endTransmission() == 0) s += String(" 0x") + String(dir, HEX);
  }
  info(s == "I2C:" ? String("I2C: ningun dispositivo") : s);
}

// ---------------------------------------------------------------- Comandos
static void iniciarRafaga(uint32_t segundos);
static void detenerRafaga();
static void activarWifi(uint32_t minutos);
static void apagarWifi();

// Aplica un comando validando rangos. Lo usan el NRF24 (ACK) y el puerto USB.
static void aplicarComando(const Comando &c) {
  if (c.id == 0 || c.id == ultimoCmd) return;  // vacío o repetido
  bool ok = true;
  switch (c.codigo) {
    case CMD_INICIAR_RAFAGA:
      ok = !enRafaga && c.valor >= 10 && c.valor <= RAFAGA_S_MAX;
      if (ok) iniciarRafaga((uint32_t)c.valor);
      break;
    case CMD_DETENER_RAFAGA:
      detenerRafaga();
      break;
    case CMD_FIJAR_FS:
      ok = !enRafaga && c.valor >= FS_HZ_MIN && c.valor <= FS_HZ_MAX;
      if (ok) { fsHz = (uint8_t)c.valor; prefs.putUChar("fs", fsHz); }
      break;
    case CMD_WIFI_MANT:
      ok = c.valor >= 0 && c.valor <= 120;
      if (ok) { if (c.valor == 0) apagarWifi(); else activarWifi((uint32_t)c.valor); }
      break;
    case CMD_FIJAR_HORA:
      ok = rtcOk && c.valor > 1700000000;  // descarta horas absurdas
      if (ok) { RtcDateTime t; t.InitWithUnix32Time((uint32_t)c.valor); rtc.SetDateTime(t); }
      break;
    case CMD_PEDIR_ESTADO:
      break;
    default:
      ok = false;
  }
  cmdRechazado = !ok;
  ultimoCmd = c.id;
  forzarLatido = true;
  info(String("comando ") + c.id + " codigo " + c.codigo + (ok ? " aplicado" : " rechazado"));
}

// Envía por radio y, si la estación devolvió un comando en el ACK, lo aplica.
static bool enviarRadio(const void *datos, uint8_t largo) {
  if (!radioOk) return false;
  // No se usa radio.write(): en RF24 1.6.2, si el NRF24 nunca termina el envío
  // (CE o alimentación del módulo fallando), errHandler() revisa el puntero
  // doRecovery en vez de su valor y write() queda en un ciclo infinito; la boya
  // se congela (visto el 2026-12-15). writeFast + txStandBy(0) hace un solo
  // envío con los reintentos automáticos, igual que write(), pero con un tiempo
  // máximo de ~95 ms.
  bool entregado = radio.writeFast(datos, largo) && radio.txStandBy(0);
  radio.clearStatusFlags();
  if (!entregado) fallasRadio++;
  if (entregado && radio.available()) {
    uint8_t n = radio.getDynamicPayloadSize();
    if (n == sizeof(Comando)) {
      Comando c;
      radio.read(&c, sizeof(c));
      if (c.tipo == PAQ_COMANDO) aplicarComando(c);
    } else {
      radio.flush_rx();
    }
  }
  return entregado;
}

// ---------------------------------------------------------------- Estado / latido
static void enviarEstado() {
  PaqueteEstado e{};
  e.tipo = PAQ_ESTADO;
  e.id_boya = ID_BOYA;
  e.seq = seqRadio++;
  e.hora_unix = horaUnix();
  e.vbat_mv = leerVbatMv();
  e.banderas = banderas();
  e.fs_hz = fsHz;
  e.rafaga = numRafaga;
  e.ultimo_cmd = ultimoCmd;
  enviarRadio(&e, sizeof(e));
  Serial.printf("E,%u,%lu,%u,%u,%u,%u,%u\n", e.seq, (unsigned long)e.hora_unix, e.vbat_mv,
                e.banderas, e.fs_hz, e.rafaga, e.ultimo_cmd);
}

// ---------------------------------------------------------------- Ráfagas
static void iniciarRafaga(uint32_t segundos) {
  numRafaga++;
  prefs.putUShort("rafaga", numRafaga);
  duracionRafagaMs = segundos * 1000UL;

  if (sdOk) {
    char nombre[16];
    snprintf(nombre, sizeof(nombre), "/R%05u.csv", numRafaga);
    archivo = SD.open(nombre, FILE_WRITE);
    if (archivo) {
      archivo.printf("# boya=%d,fw=%s,protocolo=%d,fs_hz=%u,acc_g=%d,gir_dps=%d,inicio_unix=%lu,rafaga=%u,who_am_i=0x%02X,mag=%s\n",
                     ID_BOYA, VERSION_FIRMWARE, PROTOCOLO_VERSION, fsHz, IMU_RANGO_ACC_G,
                     IMU_RANGO_GIR_DPS, (unsigned long)horaUnix(), numRafaga, imu.whoAmI(),
                     magExt.ok() ? "qmc5883p" : (imu.magOk() ? "ak8963" : "ninguno"));
      archivo.println("t_ms,ax,ay,az,gx,gy,gz,mx,my,mz");
    } else {
      info("no se pudo crear el archivo de la ráfaga");
    }
  }
  t0RafagaMs = millis();
  ultimoFlushMs = t0RafagaMs;
  proxMuestraUs = micros();
  enRafaga = true;
  info(String("ráfaga ") + numRafaga + " iniciada, " + segundos + " s a " + fsHz + " Hz");
}

static void detenerRafaga() {
  if (!enRafaga) return;
  enRafaga = false;
  if (archivo) archivo.close();
  info(String("ráfaga ") + numRafaga + " terminada");
  forzarLatido = true;
}

static void tomarMuestra() {
  LecturaImu l;
  if (!imu.leer(l)) return;
  if (magExt.ok()) magExt.leer(l.mag);
  uint32_t t = millis() - t0RafagaMs;

  if (archivo) {
    archivo.printf("%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d\n", (unsigned long)t, l.acc[0], l.acc[1], l.acc[2],
                   l.gir[0], l.gir[1], l.gir[2], l.mag[0], l.mag[1], l.mag[2]);
    if (millis() - ultimoFlushMs > 1000) { archivo.flush(); ultimoFlushMs = millis(); }
  }

  PaqueteMuestra p{};
  p.tipo = PAQ_MUESTRA;
  p.id_boya = ID_BOYA;
  p.seq = seqRadio++;
  p.t_ms = t;
  memcpy(p.acc, l.acc, sizeof(p.acc));
  memcpy(p.gir, l.gir, sizeof(p.gir));
  memcpy(p.mag, l.mag, sizeof(p.mag));
  enviarRadio(&p, sizeof(p));

  Serial.printf("M,%u,%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d\n", p.seq, (unsigned long)t, l.acc[0], l.acc[1],
                l.acc[2], l.gir[0], l.gir[1], l.gir[2], l.mag[0], l.mag[1], l.mag[2]);
}

// ---------------------------------------------------------------- WiFi de mantenimiento
static void paginaEstado() {
  String h = "<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
             "<title>Boya</title></head><body style='font-family:sans-serif'>";
  h += "<h2>Boya " + String(ID_BOYA) + " &middot; firmware " + VERSION_FIRMWARE + "</h2><ul>";
  h += "<li>IMU: WHO_AM_I 0x" + String(imu.whoAmI(), HEX) + (magExt.ok() ? ", magnetómetro QMC5883P OK" : imu.magOk() ? ", magnetómetro AK8963 OK" : ", SIN magnetómetro") + "</li>";
  h += "<li>microSD: " + String(sdOk ? "OK" : "falla") + "</li>";
  h += "<li>Reloj (hora Unix): " + String(horaUnix()) + "</li>";
  h += "<li>Radio: " + String(radioOk ? "OK" : "falla") + "</li>";
  h += "<li>Muestreo: " + String(fsHz) + " Hz &middot; última ráfaga: " + String(numRafaga) + (enRafaga ? " (en curso)" : "") + "</li>";
  h += "</ul><p><a href='/archivos'>Archivos de la microSD</a></p>";
  h += "<p>Actualizar firmware: desde PlatformIO con <code>pio run -e ota -t upload</code>.</p></body></html>";
  web.send(200, "text/html", h);
}

static void paginaArchivos() {
  if (!sdOk) { web.send(500, "text/plain", "microSD no disponible"); return; }
  String h = "<html><head><meta charset='utf-8'></head><body style='font-family:sans-serif'><h2>Archivos</h2><ul>";
  File raiz = SD.open("/");
  for (File f = raiz.openNextFile(); f; f = raiz.openNextFile()) {
    if (!f.isDirectory()) {
      String n = String(f.name());
      if (!n.startsWith("/")) n = "/" + n;
      h += "<li><a href='/descargar?f=" + n + "'>" + n + "</a> (" + String((unsigned long)f.size()) + " B)</li>";
    }
    f.close();
  }
  h += "</ul></body></html>";
  web.send(200, "text/html", h);
}

static void descargar() {
  String n = web.arg("f");
  if (!sdOk || n.indexOf("..") >= 0 || !SD.exists(n)) { web.send(404, "text/plain", "no existe"); return; }
  if (enRafaga && archivo && n == String(archivo.path())) { web.send(409, "text/plain", "ráfaga en curso"); return; }
  File f = SD.open(n, FILE_READ);
  web.streamFile(f, "text/csv");
  f.close();
}

static void activarWifi(uint32_t minutos) {
  wifiHastaMs = millis() + minutos * 60000UL;
  if (wifiActivo) return;
  WiFi.mode(WIFI_AP);
  WiFi.softAP(WIFI_AP_SSID, WIFI_AP_CLAVE, 1);  // canal 1, lejos del canal del NRF24
  web.begin();
  ArduinoOTA.begin();
  wifiActivo = true;
  info(String("WiFi de mantenimiento activo en ") + WiFi.softAPIP().toString());
}

static void apagarWifi() {
  if (!wifiActivo) return;
  ArduinoOTA.end();
  web.stop();
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_OFF);
  wifiActivo = false;
  info("WiFi de mantenimiento apagado");
}

// ---------------------------------------------------------------- Puerto USB
// Acepta "C,<id>,<codigo>,<valor>" (mismo formato que la estación).
static void leerSerie() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n') {
      lineaSerie.trim();
      if (lineaSerie.startsWith("C,")) {
        int a = lineaSerie.indexOf(',', 2), b = lineaSerie.indexOf(',', a + 1);
        if (a > 0 && b > 0) {
          Comando c{PAQ_COMANDO, (uint8_t)lineaSerie.substring(2, a).toInt(),
                    (uint8_t)lineaSerie.substring(a + 1, b).toInt(), (int32_t)lineaSerie.substring(b + 1).toInt()};
          aplicarComando(c);
        }
      }
      lineaSerie = "";
    } else if (lineaSerie.length() < 64) {
      lineaSerie += ch;
    }
  }
}

// ---------------------------------------------------------------- setup / loop
void setup() {
  Serial.begin(115200);
  delay(200);
  info(String("boya ") + ID_BOYA + " firmware " + VERSION_FIRMWARE);

  prefs.begin("boya", false);
  fsHz = prefs.getUChar("fs", FS_HZ_DEFECTO);
  numRafaga = prefs.getUShort("rafaga", 0);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  Wire.setClock(400000);
  imu.iniciar(Wire, IMU_DIR_I2C, IMU_RANGO_ACC_G, IMU_RANGO_GIR_DPS, IMU_DLPF_CFG);
  info(String("IMU WHO_AM_I=0x") + String(imu.whoAmI(), HEX) + (imu.magOk() ? " magnetometro OK" : " SIN magnetometro"));
  if (imu.whoAmI() == 0x70) info("ATENCION: es un MPU-6500, sin magnetometro interno");
  magExt.iniciar(Wire, MAG_QMC_DIR_I2C, MAG_QMC_CTRL1, MAG_QMC_CTRL2);
  info(magExt.ok() ? String("magnetometro QMC5883P OK (0x2c)")
                   : String("magnetometro QMC5883P no detectado (chip id 0x") + String(magExt.chipId(), HEX) + ")");
  if (!imu.magOk() && !magExt.ok()) info("ATENCION: sin magnetometro, no hay direccion");
  escanearI2C();

  SPI.begin(PIN_SD_SCK, PIN_SD_MISO, PIN_SD_MOSI, PIN_SD_CS);
  sdOk = SD.begin(PIN_SD_CS, SPI);
  info(String("microSD ") + (sdOk ? "OK" : "FALLA"));
  if (sdOk) describirSd();

  rtc.Begin();
  if (rtc.GetIsWriteProtected()) rtc.SetIsWriteProtected(false);
  rtcOk = detectarRtc();
  if (rtcOk) {
    if (!rtc.GetIsRunning()) rtc.SetIsRunning(true);
    info(String("reloj: ") + (rtc.GetDateTime().IsValid() ? "hora valida" : "sin hora valida (sincronizar desde la app)"));
  } else {
    info("reloj: DS1302 no detectado");
  }

  spiNrf.begin(PIN_NRF_SCK, PIN_NRF_MISO, PIN_NRF_MOSI, PIN_NRF_CSN);
  radioOk = radio.begin(&spiNrf) && radio.isChipConnected();
  if (radioOk) {
    radio.setChannel(NRF_CANAL);
    radio.setDataRate(RF24_250KBPS);
    radio.setPALevel(NRF_POTENCIA);
    radio.enableDynamicPayloads();
    radio.enableAckPayload();
    radio.setRetries(NRF_RETARDO_REINT, NRF_REINTENTOS);
    radio.openWritingPipe((const uint8_t *)NRF_DIRECCION);
    radio.stopListening();
  }
  info(String("radio ") + (radioOk ? "OK" : "FALLA"));

  // Rutas y OTA se configuran una sola vez; activarWifi() solo los enciende.
  web.on("/", paginaEstado);
  web.on("/archivos", paginaArchivos);
  web.on("/descargar", descargar);
  ArduinoOTA.setHostname(WIFI_AP_SSID);
  ArduinoOTA.setPassword(OTA_CLAVE);
  ArduinoOTA.onStart([]() { detenerRafaga(); });
  activarWifi(WIFI_MIN_AL_ENCENDER);
}

void loop() {
  leerSerie();

  if (enRafaga) {
    if (millis() - t0RafagaMs >= duracionRafagaMs) {
      detenerRafaga();
    } else if ((int32_t)(micros() - proxMuestraUs) >= 0) {
      proxMuestraUs += 1000000UL / fsHz;
      tomarMuestra();
    }
  } else if (forzarLatido || millis() - ultimoLatidoMs >= LATIDO_MS) {
    ultimoLatidoMs = millis();
    forzarLatido = false;
    enviarEstado();
  }
  if (enRafaga && forzarLatido) {  // confirma comandos durante la ráfaga sin esperar
    forzarLatido = false;
    enviarEstado();
  }

  if (wifiActivo) {
    web.handleClient();
    ArduinoOTA.handle();
    bool hayClientes = WiFi.softAPgetStationNum() > 0;
    if (!hayClientes && (int32_t)(millis() - wifiHastaMs) >= 0) apagarWifi();
  }
}
