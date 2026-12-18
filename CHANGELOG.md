# Cambios

## v0.4.0 (2026-12-18): altura y periodo, probados en el canal

Reúne los hitos de banco de pruebas, enlace de radio y altura y periodo.

**Boya**
- IMU, magnetómetro GY-273 (QMC5883P, driver propio), microSD y NRF24 probados; funciona con batería dentro del casco.
- Corrige un bloqueo de la radio: un envío que no termina se abandona en ~95 ms.
- Descarga de los CSV por WiFi y carga de firmware por OTA. Las claves salen del repositorio.

**Estación**
- Banderín y buzzer con ángulos, tonos y ritmo ajustables desde la app y guardados en la estación.
- Prueba de los niveles de alerta sin la boya.

**App**
- Interfaz rediseñada en español, con modo claro y oscuro. Python 3.13.
- Altura y periodo ola por ola (cruce por cero), espectro con más resolución, sesgo del giróscopo y rumbo de 16 puntos.
- Umbrales de alerta editables; puerto serie automático; arranque con un clic en Linux.
- ThingSpeak con cola en disco: sin internet, los resultados se suben después con su hora original.
- Los archivos se leen y escriben siempre en UTF-8, también en Windows.

**Documentación**
- README, guía de instalación, procesamiento, ensayos y comentarios en todo el código.

**Limitación conocida:** la dirección está verificada con oleaje sintético, pero falta alinear y calibrar el GY-273 para validarla con la boya real.

## v0.1.0 (2026-12-11): esqueleto

- Arquitectura híbrida (opción C): la boya adquiere, el PC procesa, la estación alerta.
- Protocolo NRF24 y USB versión 1.
- Firmware de la boya y de la estación escritos, **sin compilar todavía**.
- App en Python: procesamiento (Welch, Hm0, Tp, θ náutica), interfaz NiceGUI, simulador, ThingSpeak.
- 17 pruebas: procesamiento con oleaje sintético, protocolo e interfaz de punta a punta.
