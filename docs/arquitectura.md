# Arquitectura

El sistema tiene tres partes: la **boya** adquiere, la **estación** en tierra hace de puente
y muestra la alerta, y el **PC** procesa, guarda y publica.

<p align="center"><img src="img/arquitectura.png" alt="Arquitectura del sistema" width="90%"/></p>

## Flujo de una medición

1. **Preparación:** revisar el estado de los sensores en la app, medir el sesgo del giróscopo
   con la boya quieta y fijar los umbrales y la frecuencia de muestreo.
2. **Ráfaga:** la boya muestrea a fs fija, guarda en la microSD y envía cada muestra
   por NRF24. La estación la reenvía al PC.
3. **Procesamiento en el PC:** rejilla uniforme (se interpolan las pérdidas), orientación,
   aceleración ENU, Welch, Hm0, Tp y θ. Se guardan el CSV y `resultados.csv`.
4. **Alerta:** el PC calcula el nivel con H1 y H2 y lo envía a la estación cada 2 s;
   la estación mueve el servo y el buzzer.
5. **Internet:** el PC publica los resultados en ThingSpeak. Sin conexión quedan en una cola
   en disco y se suben después con su hora original.
6. **Cierre:** descargar el CSV de la microSD por el WiFi de la boya y reprocesarlo
   si hubo pérdidas.

## Qué pasa si algo falla

| Falla | Respuesta del sistema |
|---|---|
| Se pierden paquetes de radio | Se interpolan. Si falta más del 10 %, el resultado se marca no confiable y se usa el CSV de la microSD |
| La microSD no responde | La boya sigue transmitiendo; el PC guarda su propio CSV |
| La boya deja de transmitir o la app se cierra | A los 15 s la estación pasa a «Sin datos» |
| Se desconecta la estación | La app reintenta cada 2 s y vuelve a encontrar el puerto |
| La radio no termina un envío | El envío se abandona en ~95 ms y el muestreo continúa |
| No hay internet | Los resultados esperan en la cola |

## Por qué cada decisión

| Decisión | Razón |
|---|---|
| Procesar en Python, no en la boya | SciPy y NumPy son verificables con pruebas; la FFT y los espectros cruzados en el ESP32 son difíciles de depurar |
| Un solo camino de datos (NRF24 → USB) | El mismo código en el canal y en el mar |
| Boya por USB con el mismo protocolo | El banco de pruebas no necesita la estación |
| WiFi de la boya solo de mantenimiento | Descarga de los datos y OTA con el casco sellado, sin otro camino de datos que mantener |
| Comandos dentro del ACK | La boya siempre transmite y la estación contesta en el acuse: no hay que coordinar turnos de recepción |
| NRF24 en un bus SPI aparte de la microSD | Se evitan conflictos de MISO entre módulos |
| Driver propio de la IMU | La biblioteca más usada para el MPU-9250 está archivada y no da soporte a clones; el driver propio informa el WHO_AM_I |
| espressif32 6.12.0 (Arduino 2.0.17) | Núcleo estable y compatible con la mayoría de bibliotecas |
