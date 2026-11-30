# Puente facturación ⇄ inventario

Hace que cada venta del sistema de facturación (PC) reste stock en la app del celular, y que el conteo del celular siga válido mientras se vende.

## Cómo funciona

```
Sistema de facturación (PC) ──registrar_venta()──▶ mov-<pc>-<fecha>.json ─┐
                                                                           ▼
                                   Carpeta "Claude App de Inventario" en Google Drive
                                                                           ▲
App del celular ◀── lee catalog.json, ov.json y mov-*.json ────────────────┘

Stock = último conteo (o stock inicial si nunca se contó) − ventas hechas DESPUÉS de ese conteo
```

- La app sincroniza al abrirla, al guardar algo y cada minuto mientras está abierta.
- Un conteo nuevo en el celular reemplaza el número anterior. Solo se restan las ventas posteriores a ese conteo.
- Si se vende más de lo que hay, el stock sale **negativo** y la app lo muestra en rojo.

## Instalación en la PC

1. Instala **Google Drive para escritorio** e inicia sesión con una cuenta que tenga acceso a la carpeta "Claude App de Inventario". Esa carpeta debe estar disponible sin conexión (clic derecho, "Disponible sin conexión") para que los archivos existan en la PC.
2. Copia `puente_inventario.py` junto a tu sistema de facturación. Necesita Python 3.8 o más. No instala nada.
3. Dile dónde está la carpeta, con **una** de estas dos formas:
   - Variable de entorno `INVENTARIO_CARPETA` con la ruta, por ejemplo `G:\Mi unidad\Claude App de Inventario`.
   - Un archivo `puente_config.json` junto al módulo: `{"carpeta": "G:\\Mi unidad\\Claude App de Inventario"}`.

## Conectarlo a tu sistema de facturación

Dentro de la función que guarda la factura, después de guardarla, agrega:

```python
from puente_inventario import registrar_venta

registrar_venta(
    [(linea.codigo, linea.cantidad) for linea in factura.lineas],   # (Código del producto, cantidad)
    ref=factura.numero,                                              # número de factura
)
```

- `codigo` es la columna **Código** del inventario (la misma del Excel).
- Una cantidad negativa es una devolución y suma stock. Para una nota de crédito, llama con cantidades negativas.
- Llamar dos veces con la misma factura no resta dos veces.
- Si tu sistema no está hecho en Python, usa la línea de comandos:

```
python puente_inventario.py venta F-001-000123 CF6038:2 079567590361:1
python puente_inventario.py stock CF6038
```

Para mostrar el stock dentro de la facturación o avisar si no alcanza:

```python
from puente_inventario import stock_actual
s = stock_actual("CF6038")      # {'codigo': ..., 'descripcion': ..., 'stock': 48.0, 'contado': False} o None
```

## Pruebas

```
python test_puente.py
```

## Límites que conviene conocer

- **No es instantáneo.** Drive para escritorio sube el archivo en segundos y la app lo lee en un minuto como máximo. Es casi en tiempo real, no inmediato.
- **Los relojes cuentan.** Se compara la hora de la PC con la hora del celular para saber si una venta fue antes o después de un conteo. Mantén ambos con hora automática.
- **Los productos se buscan por Código.** Si el sistema de facturación usa otro código distinto al del Excel, esa venta no se aplica a ningún producto. También se puede identificar por ID AppConto (campo `xid` en el movimiento).
- **Dos PC.** Cada PC escribe su propio archivo (`mov-<nombre-de-pc>-<fecha>.json`), así no se pisan.
- **El stock negativo no se corrige solo.** Hay que contar el producto en el celular.
- **Archivos temporales.** El módulo escribe primero a un archivo `~$…tmp` y lo reemplaza. No verifiqué que Drive para escritorio ignore esos temporales. Si ves archivos así subiendo a Drive, avísame.
