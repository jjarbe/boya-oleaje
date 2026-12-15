# Protocolo

Fuente única de verdad: `comun/protocolo/protocolo.h` (versión 1). La app lo
replica en `app/boya_app/protocolo.py` y `app/tests/test_protocolo.py` compara
ambos.

## Enlace NRF24 (binario, boya ⇄ estación)

Canal 108, 250 kbps, longitud dinámica, ACK con datos activado, dirección `BOYA1`.

### PaqueteMuestra (boya → estación), 26 bytes

| Campo | Tipo | Bytes | Nota |
|---|---|---|---|
| tipo | uint8 | 1 | 1 |
| id_boya | uint8 | 1 | |
| seq | uint16 | 2 | sube en cada paquete; los saltos son paquetes perdidos |
| t_ms | uint32 | 4 | ms desde el inicio de la ráfaga |
| acc[3] | int16 | 6 | cuentas, ±2 g |
| gir[3] | int16 | 6 | cuentas, ±250 °/s |
| mag[3] | int16 | 6 | cuentas corregidas con ASA, ejes del AK8963 |

### PaqueteEstado (boya → estación), 15 bytes

tipo = 2, id_boya, seq, hora_unix (uint32), vbat_mv (uint16), banderas (uint8),
fs_hz (uint8), rafaga (uint16), ultimo_cmd (uint8).

Banderas: bit 0 IMU_OK (acelerómetro y giroscopio), 1 SD_OK, 2 RELOJ_OK, 3 GNSS_FIX, 4 RAFAGA, 5 WIFI_ACTIVO, 6 CMD_RECHAZO, 7 MAG_OK (magnetómetro AK8963 o QMC5883P; desde el 2026-12-15, antes IMU_OK lo exigía).

### Comando (estación → boya, en el ACK), 7 bytes

tipo = 3, id (1–255; 0 = vacío), codigo, valor (int32).

| Código | Nombre | Valor | Rango aceptado por la boya |
|---|---|---|---|
| 1 | INICIAR_RAFAGA | duración (s) | 10–3600, sin ráfaga en curso |
| 2 | DETENER_RAFAGA | — | — |
| 3 | FIJAR_FS | Hz | 5–50, sin ráfaga en curso |
| 4 | WIFI_MANT | minutos | 0–120 (0 apaga) |
| 5 | FIJAR_HORA | hora Unix (s) | > 1 700 000 000 |
| 6 | PEDIR_ESTADO | — | — |

La estación deja el comando cargado en el ACK hasta que la boya reporta ese id
en `ultimo_cmd`. La boya ignora un id repetido.

## Puerto USB (texto, 115200 baudios, una línea por mensaje)

El mismo formato sirve para la estación y para la boya conectada directo al PC.

| Línea | Sentido | Contenido |
|---|---|---|
| `M,seq,t_ms,ax,ay,az,gx,gy,gz,mx,my,mz` | ESP32 → PC | muestra cruda |
| `E,seq,hora_unix,vbat_mv,banderas,fs_hz,rafaga,ultimo_cmd` | ESP32 → PC | estado de la boya |
| `L,recibidos,perdidos,ms_desde_ultimo` | estación → PC | estado del enlace, cada 1 s |
| `I,texto` | ESP32 → PC | información y diagnóstico |
| `C,id,codigo,valor` | PC → ESP32 | comando para la boya |
| `N,nivel` | PC → estación | nivel de alerta 0–3, cada 2 s |

## ThingSpeak (PC → internet)

| Campo | Contenido |
|---|---|
| 1 | Hm0 (m) |
| 2 | Tp (s) |
| 3 | θ (°, náutica) |
| 4 | nivel de alerta |
| 5 | batería de la boya (V) |
| 6 | paquetes perdidos |
| 7 | banderas |
| 8 | libre (sensores adicionales) |

## CSV de ráfaga (microSD y PC)

```
# boya=1,fw=0.1.0,protocolo=1,fs_hz=20,acc_g=2,gir_dps=250,inicio_unix=…,rafaga=5,who_am_i=0x71
t_ms,ax,ay,az,gx,gy,gz,mx,my,mz
```
