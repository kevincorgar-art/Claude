import json, os, tempfile, unittest
import puente_inventario as p

# catálogo: [codigo, desc, precio, iva, categoria, stockMin, costo, idAppConto, idNuevo, stockInicial]
CATALOGO = [
    ["A1", "Producto A", 1.0, "IVA 15%", "x", None, None, 101, "", 50],
    ["B2", "Producto B", 2.0, "IVA 15%", "x", None, None, 102, "", 50],
    ["N9", "Producto nuevo", 3.0, "IVA 15%", "x", None, None, "", "nabc", 0],
]
T0 = 1_700_000_000_000


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for nombre, datos in (("catalog.json", CATALOGO), ("ov.json", {})):
            with open(os.path.join(self.d, nombre), "w", encoding="utf-8") as f:
                json.dump(datos, f)

    def stock(self, c):
        return p.stock_actual(c, self.d)["stock"]

    def test_venta_resta_del_stock_inicial(self):
        p.registrar_venta([("A1", 2), ("B2", 1)], "F-1", self.d, T0)
        self.assertEqual(self.stock("A1"), 48)
        self.assertEqual(self.stock("B2"), 49)

    def test_idempotente_por_factura(self):
        self.assertEqual(p.registrar_venta([("A1", 2)], "F-1", self.d, T0), 1)
        self.assertEqual(p.registrar_venta([("A1", 2)], "F-1", self.d, T0 + 5), 0)
        self.assertEqual(self.stock("A1"), 48)

    def test_lineas_repetidas_se_suman(self):
        p.registrar_venta([("A1", 1), ("a1 ", 2)], "F-2", self.d, T0)
        self.assertEqual(self.stock("A1"), 47)

    def test_devolucion_suma(self):
        p.registrar_venta([("A1", 3)], "F-3", self.d, T0)
        p.registrar_venta([("A1", -1)], "D-3", self.d, T0 + 1)
        self.assertEqual(self.stock("A1"), 48)

    def test_conteo_posterior_reemplaza_y_solo_restan_ventas_nuevas(self):
        p.registrar_venta([("A1", 10)], "F-4", self.d, T0)          # antes del conteo
        with open(os.path.join(self.d, "ov.json"), "w") as f:
            json.dump({"101": {"t": T0 + 100, "s": 20, "ct": T0 + 100}}, f)
        self.assertEqual(self.stock("A1"), 20)                        # el conteo manda
        p.registrar_venta([("A1", 4)], "F-5", self.d, T0 + 200)      # después del conteo
        self.assertEqual(self.stock("A1"), 16)

    def test_producto_nuevo_y_codigo_desconocido(self):
        p.registrar_venta([("N9", 1), ("NO-EXISTE", 5)], "F-6", self.d, T0)
        self.assertEqual(self.stock("N9"), -1)                        # stock negativo se permite y se ve
        self.assertIsNone(p.stock_actual("NO-EXISTE", self.d))

    def test_codigo_vacio_falla(self):
        with self.assertRaises(ValueError):
            p.registrar_venta([("", 1)], "F-7", self.d, T0)

    def test_archivo_por_dia_y_pc(self):
        p.registrar_venta([("A1", 1)], "F-8", self.d, T0)
        nombres = [n for n in os.listdir(self.d) if n.startswith("mov-")]
        self.assertEqual(len(nombres), 1)
        self.assertTrue(nombres[0].endswith(".json"))
        self.assertFalse([n for n in os.listdir(self.d) if n.startswith("~$")])  # sin temporales


if __name__ == "__main__":
    unittest.main()
