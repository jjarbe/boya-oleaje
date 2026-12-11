# Cambios

## Sin publicar

- Interfaz de la app rediseñada: menú lateral, tarjetas de resultados, modo claro/oscuro, deslizadores y desplegables, en español.
- Espacio de trabajo de VS Code (`boya-oleaje.code-workspace`) para abrir los dos firmwares con PlatformIO.
- App con Python 3.13. Los dos firmwares compilan con espressif32 6.12.0 sin advertencias.

## v0.1.0 (2026-12-11): esqueleto

- Arquitectura híbrida (opción C): la boya adquiere, el PC procesa, la estación alerta.
- Protocolo NRF24 y USB versión 1.
- Firmware de la boya y de la estación escritos, **sin compilar todavía**.
- App en Python: procesamiento (Welch, Hm0, Tp, θ náutica), interfaz NiceGUI, simulador, ThingSpeak.
- 17 pruebas: procesamiento con oleaje sintético, protocolo e interfaz de punta a punta.
