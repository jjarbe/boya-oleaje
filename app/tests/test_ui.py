"""Prueba de la interfaz sin navegador (simulación de usuario de NiceGUI)."""
import asyncio
from pathlib import Path

from nicegui.testing.user_simulation import user_simulation

APP = Path(__file__).parent / "app_prueba.py"


def test_rafaga_completa_desde_la_interfaz():
    async def flujo():
        async with user_simulation(main_file=APP) as user:
            await user.open("/")
            await user.should_see("Boya direccional de oleaje")
            await user.should_see("Conectado", retries=50)
            user.find("Iniciar ráfaga").click()
            await user.should_see("Ráfaga en curso", retries=50)
            # 120 s simulados a 20x = 6 s, más el procesamiento
            for _ in range(60):
                await asyncio.sleep(0.5)
                try:
                    await user.should_see("Hm0 =", retries=1)
                    return
                except AssertionError:
                    continue
            raise AssertionError("no apareció el resultado de la ráfaga")

    asyncio.run(flujo())


def test_ajustes_de_la_estacion_en_la_interfaz():
    async def flujo():
        async with user_simulation(main_file=APP) as user:
            await user.open("/?seccion=estacion")
            await user.should_see("Calibrar banderín (servo)")
            # la app pide los ajustes (K) y muestra los de fábrica del simulador
            await user.should_see("Guardado en la estación: Sin datos 0°", retries=50)
            await user.should_see("Verde 1000 Hz", retries=5)

    asyncio.run(flujo())


def test_umbrales_en_la_interfaz():
    async def flujo():
        async with user_simulation(main_file=APP) as user:
            await user.open("/?seccion=estacion")
            await user.should_see("Umbrales de alerta")
            await user.should_see("Aplicados: H1 = 0.1 m, H2 = 0.3 m")
            user.find("Sin umbrales").click()
            await user.should_see("Aplicados: sin umbrales", retries=10)

    asyncio.run(flujo())


def test_tarjeta_thingspeak_en_la_interfaz():
    async def flujo():
        async with user_simulation(main_file=APP) as user:
            await user.open("/?seccion=estacion")
            await user.should_see("Monitoreo remoto (ThingSpeak)")
            await user.should_see("Estado: desactivado", retries=10)

    asyncio.run(flujo())
