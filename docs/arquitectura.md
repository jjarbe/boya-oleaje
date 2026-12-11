# Arquitectura

Opción C (híbrida), decidida el 2026-12-10. El resumen y las razones están en
`CLAUDE.md`. El diseño completo, con el esquemático y el flujo de trabajo, está en el
documento [App web de control: flujo de trabajo y esquemático](https://claude.ai/artifact/DSDvBzPCdbumqKRds7XusR).

## Flujo de una medición

1. **Preparación** (boya en tierra, conectada por USB o a través de la estación):
   autodiagnóstico, sincronizar la hora desde el PC, calibrar y fijar la frecuencia de muestreo.
2. **Ráfaga:** la boya muestrea a fs fija, guarda en la microSD y envía cada muestra
   por NRF24. La estación la reenvía al PC.
3. **Procesamiento en el PC:** rejilla uniforme (se interpolan las pérdidas), orientación,
   aceleración ENU, Welch, Hm0, Tp y θ. Se guardan el CSV y `resultados.csv`.
4. **Alerta:** el PC calcula el nivel con H1 y H2 y lo envía a la estación cada 2 s;
   la estación mueve el servo y el buzzer.
5. **Internet:** el PC publica los resultados en ThingSpeak.
6. **Cierre:** descargar el CSV de la microSD por el WiFi de la boya y reprocesarlo
   si hubo pérdidas.

## Por qué cada decisión

| Decisión | Razón |
|---|---|
| Procesar en Python, no en la boya | SciPy y NumPy son verificables con pruebas; la FFT y los espectros cruzados en el ESP32 son difíciles de depurar |
| Un solo camino de datos (NRF24 → USB) | El mismo código en el canal y en el mar |
| Boya por USB con el mismo protocolo | El banco de pruebas no necesita la estación |
| WiFi de la boya solo de mantenimiento | Descarga de los datos y OTA con el casco sellado, sin otro camino de datos que mantener |
| NRF24 en un bus SPI aparte de la microSD | Se evitan conflictos de MISO entre módulos |
| Driver propio de la IMU | La biblioteca más usada para el MPU-9250 está archivada y no da soporte a clones; el driver propio informa el WHO_AM_I |
| espressif32 6.12.0 (Arduino 2.0.17) | Núcleo estable y compatible con la mayoría de bibliotecas |
