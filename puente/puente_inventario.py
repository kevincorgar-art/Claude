#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Puente entre el sistema de facturación (PC) y la app de inventario (celular).

Cómo funciona
- Las dos usan la misma carpeta de Google Drive ("Claude App de Inventario").
  En la PC se instala "Google Drive para escritorio" y esa carpeta aparece como una carpeta normal.
- Cuando el sistema de facturación vende, llama a registrar_venta(). Este módulo agrega las ventas a un
  archivo mov-<pc>-<fecha>.json dentro de esa carpeta. La app del celular lo lee y resta lo vendido.
- Stock = último conteo (o stock inicial si nunca se contó) - ventas hechas DESPUÉS de ese conteo.
  Así se puede contar en el celular mientras se sigue vendiendo en la PC.

Solo usa la biblioteca estándar de Python 3.8+. No necesita instalar nada.
"""
import argparse
import json
import os
import re
import socket
import sys
import tempfile
import time

ENV = "INVENTARIO_CARPETA"


# ---------------------------------------------------------------- configuración
def carpeta(ruta=None):
    """Ruta local de la carpeta de Drive. Orden: argumento, variable de entorno, puente_config.json."""
    c = ruta or os.environ.get(ENV)
    if not c:
        cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puente_config.json")
        if os.path.exists(cfg):
            with open(cfg, encoding="utf-8") as f:
                c = json.load(f).get("carpeta")
    if not c or not os.path.isdir(c):
        raise RuntimeError(
            "No encuentro la carpeta del inventario. Define la variable %s o crea puente_config.json "
            'con {"carpeta": "C:\\\\ruta\\\\a\\\\Claude App de Inventario"}.' % ENV
        )
    return c


def _pc():
    return re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname()) or "pc"


# ---------------------------------------------------------------- escritura segura
class _Candado:
    """Evita que dos procesos de esta PC escriban el mismo archivo a la vez."""

    def __init__(self):
        self.ruta = os.path.join(tempfile.gettempdir(), "inventario-puente.lock")

    def __enter__(self):
        limite = time.time() + 10
        while True:
            try:
                self.fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:  # un candado de más de 30 s quedó huérfano
                    if time.time() - os.path.getmtime(self.ruta) > 30:
                        os.remove(self.ruta)
                        continue
                except OSError:
                    pass
                if time.time() > limite:
                    raise TimeoutError("No pude bloquear el archivo de ventas")
                time.sleep(0.05)

    def __exit__(self, *a):
        os.close(self.fd)
        try:
            os.remove(self.ruta)
        except OSError:
            pass


def _leer(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return defecto


def _escribir_atomico(ruta, datos):
    # se escribe a un archivo temporal y se reemplaza, para que Drive nunca suba un archivo a medias
    tmp = os.path.join(os.path.dirname(ruta), "~$" + os.path.basename(ruta) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ruta)


def _ahora_ms():
    return int(time.time() * 1000)


# ---------------------------------------------------------------- ventas
def registrar_venta(lineas, ref="", carpeta_=None, ahora_ms=None):
    """
    Registra una venta. lineas = [(codigo, cantidad), ...]. ref = número de factura.
    - Resta del stock en la app. Una cantidad negativa es una devolución (suma stock).
    - Es idempotente por (ref, código): llamar dos veces con la misma factura no resta dos veces.
    Devuelve la cantidad de movimientos nuevos.
    """
    car = carpeta(carpeta_)
    t = ahora_ms if ahora_ms is not None else _ahora_ms()
    suma = {}
    for codigo, cant in lineas:
        codigo = str(codigo).strip()
        if not codigo:
            raise ValueError("Una línea no tiene código de producto")
        cant = float(cant)
        suma[codigo] = suma.get(codigo, 0) + cant
    pc = _pc()
    dia = time.strftime("%Y-%m-%d", time.localtime(t / 1000))
    ruta = os.path.join(car, "mov-%s-%s.json" % (pc, dia))
    nuevos = 0
    with _Candado():
        existentes = _leer(ruta, [])
        ids = {m.get("id") for m in existentes}
        for codigo, cant in suma.items():
            if cant == 0:
                continue
            id_ = "%s|%s|%s" % (pc, ref, codigo) if ref else "%s|%d|%s" % (pc, t, codigo)
            if id_ in ids:
                continue
            existentes.append({"id": id_, "t": t, "code": codigo, "q": cant, "ref": str(ref)})
            ids.add(id_)
            nuevos += 1
        if nuevos:
            _escribir_atomico(ruta, existentes)
    return nuevos


# ---------------------------------------------------------------- lectura del stock (misma fórmula que la app)
def _movimientos(car):
    out = {}
    for n in sorted(os.listdir(car)):
        if n.startswith("mov-") and n.endswith(".json"):
            for m in _leer(os.path.join(car, n), []):
                if isinstance(m, dict) and "id" in m and "t" in m and "q" in m:
                    out[m["id"]] = m
    return out


def stock_todos(carpeta_=None):
    """Devuelve {codigo: {'descripcion', 'stock', 'contado'}} con el stock actual de cada producto."""
    car = carpeta(carpeta_)
    catalogo = _leer(os.path.join(car, "catalog.json"), [])
    ov = _leer(os.path.join(car, "ov.json"), {})
    movs = _movimientos(car)
    por_codigo, por_xid = {}, {}
    for r in catalogo:
        id_ = str(r[8]) if len(r) > 8 and r[8] else str(r[7])
        por_codigo[str(r[0]).strip().upper()] = id_
        if len(r) > 8 and r[8]:
            continue
        if r[7] not in ("", None):
            por_xid[str(r[7])] = id_
    ventas = {}
    for m in movs.values():
        id_ = por_codigo.get(str(m.get("code", "")).strip().upper()) or por_xid.get(str(m.get("xid", "")))
        if id_:
            ventas.setdefault(id_, []).append((m["t"], -float(m["q"])))
    out = {}
    for r in catalogo:
        id_ = str(r[8]) if len(r) > 8 and r[8] else str(r[7])
        o = ov.get(id_)
        contado = bool(o) and not o.get("del") and o.get("s") is not None
        base = o["s"] if contado else (r[9] if len(r) > 9 and r[9] else 0)
        ct = (o.get("ct") or 0) if contado else 0
        d = sum(delta for t, delta in ventas.get(id_, []) if t > ct)
        out[str(r[0])] = {"descripcion": r[1], "stock": round(base + d, 2), "contado": contado}
    return out


def stock_actual(codigo, carpeta_=None):
    """Stock actual de un producto por su Código, o None si no existe."""
    todos = stock_todos(carpeta_)
    c = str(codigo).strip().upper()
    for k, v in todos.items():
        if k.strip().upper() == c:
            return dict(v, codigo=k)
    return None


# ---------------------------------------------------------------- línea de comandos
def _main(argv):
    ap = argparse.ArgumentParser(description="Puente facturación <-> inventario")
    ap.add_argument("--carpeta", help="ruta de la carpeta de Drive")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("venta", help="registrar una venta: venta FACTURA CODIGO:CANT [CODIGO:CANT ...]")
    v.add_argument("ref")
    v.add_argument("lineas", nargs="+", help="CODIGO:CANTIDAD (cantidad negativa = devolución)")
    s = sub.add_parser("stock", help="ver el stock de un producto")
    s.add_argument("codigo")
    a = ap.parse_args(argv)
    if a.cmd == "venta":
        lineas = []
        for x in a.lineas:
            cod, _, cant = x.rpartition(":")
            lineas.append((cod, cant))
        print("movimientos nuevos:", registrar_venta(lineas, a.ref, a.carpeta))
    else:
        r = stock_actual(a.codigo, a.carpeta)
        print(json.dumps(r, ensure_ascii=False) if r else "No existe ese código")
        return 0 if r else 1
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
