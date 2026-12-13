"""Listas fijas para la base de prueba. Empresas, marcas y personas son ficticias."""

# nombre, región de planificación, peso según población, peso de pagos por SINPE
PROVINCIAS = [
    ("San José", "Central", 33, 1.15),
    ("Alajuela", "Central", 20, 1.00),
    ("Cartago", "Central", 11, 0.95),
    ("Heredia", "Central", 10, 1.20),
    ("Guanacaste", "Chorotega", 8, 1.05),
    ("Puntarenas", "Pacífico Central", 10, 0.80),
    ("Limón", "Huetar Caribe", 8, 0.65),
]

# nombre, provincia, años desde la apertura (contados desde la fecha final)
SUCURSALES = [
    ("San José Centro", "San José", 18.0),
    ("Desamparados", "San José", 11.5),
    ("Pérez Zeledón", "San José", 7.2),
    ("Alajuela Centro", "Alajuela", 14.3),
    ("San Carlos", "Alajuela", 6.1),
    ("Cartago Centro", "Cartago", 12.8),
    ("Heredia Centro", "Heredia", 9.4),
    ("Liberia", "Guanacaste", 8.6),
    ("Nicoya", "Guanacaste", 1.1),  # abre a mitad del período de ventas
    ("Puntarenas Centro", "Puntarenas", 10.2),
    ("Limón Centro", "Limón", 5.7),
]

NOMBRES = """Adriana Alejandro Ana Andrea Andrés Carlos Carolina Cristian Daniela David Diego
Esteban Fabiola Fernanda Fernando Gabriel Gloriana Guillermo Hazel Ignacio Jeffrey Jorge José
Juan Karla Kattia Keylor Laura Luis Manuel Marcela María Mariana Mauricio Melissa Minor Mónica
Natalia Óscar Pablo Paola Randall Raquel Ricardo Roberto Rodrigo Silvia Sofía Valeria Yorleny""".split()

APELLIDOS = """Aguilar Alfaro Alvarado Araya Arias Arce Badilla Barrantes Bolaños Brenes Calderón
Campos Carvajal Castro Cascante Chacón Chaves Cordero Cubero Elizondo Esquivel Fallas Fonseca
Garita González Guzmán Hernández Herrera Jiménez Leiva Madrigal Marín Méndez Mora Morales Murillo
Navarro Núñez Obando Picado Porras Quesada Quirós Ramírez Rojas Salas Sánchez Segura Solano Solís
Soto Trejos Ugalde Umaña Ureña Valverde Vargas Vega Villalobos Zamora Zúñiga""".split()

# tipo, peso, factor de volumen de compra, prefijos del nombre
TIPOS_CLIENTE = [
    ("Pulpería", 38, 0.6, ["Pulpería", "Abastecedor"]),
    ("Minisúper", 24, 1.0, ["Minisúper", "Mini Súper"]),
    ("Supermercado", 8, 2.5, ["Supermercado", "Súper"]),
    ("Soda", 15, 0.5, ["Soda"]),
    ("Restaurante", 10, 0.9, ["Restaurante", "Marisquería", "Rancho"]),
    ("Hotel", 5, 1.4, ["Hotel", "Cabinas"]),
]

NOMBRES_COMERCIO = """La Amistad|El Higuerón|La Ceiba|El Guanacaste|La Esperanza|San Rafael|El Progreso
La Central|El Yigüirro|La Guaria|Los Almendros|El Porvenir|La Esquina|Monteverde|El Cruce|Las Palmas
La Carreta|El Trapiche|Santa Elena|El Mirador|La Negrita|Los Ángeles|El Colono|La Fuente|Las Brisas
El Cafetal|La Pradera|Tres Ríos|El Molino|La Bendición|San Isidro|El Roble|La Trinidad|El Jocote
La Uruca|El Volcán|Los Sauces|La Perla|El Pochote|La Guácima""".replace("\n", "|").split("|")

PROVEEDORES = [
    ("Alimentos del Valle Central", "Costa Rica", 2), ("Granos La Cosecha", "Costa Rica", 3),
    ("Lácteos Monte Verde", "Costa Rica", 1), ("Embotelladora Río Claro", "Costa Rica", 2),
    ("Químicos del Istmo", "Costa Rica", 4), ("Cafetalera Tres Volcanes", "Costa Rica", 3),
    ("Papelera Centroamericana", "Guatemala", 9), ("Conservas Maya", "Guatemala", 8),
    ("Distribuciones Cuscatlán", "El Salvador", 10), ("Ingenio San Marcos", "Nicaragua", 6),
    ("Comercial Canalera", "Panamá", 5), ("Importadora Istmeña", "Panamá", 6),
    ("Higiene del Norte", "México", 14), ("Alimentos Azteca Real", "México", 15),
    ("Cosméticos Andinos", "Colombia", 12), ("Bebidas del Caribe", "Colombia", 13),
    ("Consumo Global Trading", "Estados Unidos", 18), ("Pacific Home Goods", "China", 45),
]

# Por categoría: marcas ficticias y (producto, [(presentación, precio en colones)])
CATALOGO = {
    "Abarrotes": (["Doña Chayo", "La Cosecha", "Buen Día"], [
        ("Arroz", [("1 kg", 890), ("2 kg", 1750), ("5 kg", 4250)]),
        ("Frijoles negros", [("800 g", 1150), ("1.8 kg", 2490)]),
        ("Frijoles rojos", [("800 g", 1190), ("1.8 kg", 2590)]),
        ("Azúcar", [("1 kg", 780), ("2 kg", 1520)]),
        ("Aceite vegetal", [("750 ml", 1390), ("1.5 L", 2650)]),
        ("Café molido", [("250 g", 1950), ("500 g", 3750)]),
        ("Pasta espagueti", [("250 g", 390), ("500 g", 750)]),
        ("Atún en agua", [("140 g", 950), ("295 g", 1850)]),
        ("Salsa de tomate", [("400 g", 790), ("1 kg", 1690)]),
        ("Harina de maíz", [("1 kg", 990)]),
        ("Sal", [("500 g", 280), ("1 kg", 490)]),
        ("Avena en hojuelas", [("400 g", 850)]),
    ]),
    "Bebidas": (["Río Claro", "Tropicalia", "Cumbre"], [
        ("Agua embotellada", [("600 ml", 450), ("1.5 L", 890), ("6 L", 1950)]),
        ("Gaseosa cola", [("600 ml", 750), ("2.5 L", 1850)]),
        ("Gaseosa naranja", [("600 ml", 750), ("2.5 L", 1790)]),
        ("Refresco de cas", [("500 ml", 690), ("1.8 L", 1590)]),
        ("Té frío limón", [("500 ml", 790), ("1.5 L", 1490)]),
        ("Jugo de naranja", [("330 ml", 650), ("1 L", 1650)]),
        ("Bebida hidratante", [("600 ml", 990)]),
        ("Bebida energética", [("355 ml", 1190)]),
        ("Leche entera", [("1 L", 890)]),
        ("Agua de coco", [("500 ml", 1150)]),
    ]),
    "Limpieza": (["Brillatico", "Hogar Limpio"], [
        ("Detergente en polvo", [("900 g", 1690), ("2.5 kg", 4350)]),
        ("Cloro", [("1 L", 750), ("3.8 L", 2290)]),
        ("Desinfectante lavanda", [("900 ml", 1250), ("3.8 L", 3950)]),
        ("Jabón lavaplatos", [("425 g", 990), ("850 g", 1790)]),
        ("Suavizante de ropa", [("850 ml", 1390), ("2.8 L", 3890)]),
        ("Papel higiénico", [("4 rollos", 1450), ("12 rollos", 3990)]),
        ("Toalla de cocina", [("2 rollos", 1290)]),
        ("Bolsas para basura", [("10 unidades", 950), ("30 unidades", 2450)]),
        ("Esponja multiuso", [("3 unidades", 790)]),
        ("Limpiavidrios", [("650 ml", 1490)]),
    ]),
    "Cuidado personal": (["Sávila Real", "Aura Fresca"], [
        ("Jabón de baño", [("110 g", 550), ("3 x 110 g", 1490)]),
        ("Champú", [("400 ml", 2390), ("750 ml", 3990)]),
        ("Acondicionador", [("400 ml", 2490)]),
        ("Pasta dental", [("75 ml", 990), ("150 ml", 1790)]),
        ("Cepillo dental", [("1 unidad", 850), ("3 unidades", 1990)]),
        ("Desodorante", [("50 g", 1890)]),
        ("Crema corporal", [("200 ml", 1790), ("400 ml", 2990)]),
        ("Bloqueador solar FPS 50", [("120 ml", 5490)]),
        ("Toallas sanitarias", [("10 unidades", 1190)]),
        ("Alcohol en gel", [("250 ml", 1290)]),
    ]),
    "Otros": (["Multiuso Tico", "Casa Lista"], [
        ("Baterías AA", [("2 unidades", 1290), ("4 unidades", 2290)]),
        ("Candelas", [("6 unidades", 850)]),
        ("Fósforos", [("10 cajas", 690)]),
        ("Bombillo LED", [("9 W", 1450), ("12 W", 1890)]),
        ("Platos desechables", [("25 unidades", 1190)]),
        ("Vasos desechables", [("50 unidades", 1390)]),
        ("Papel aluminio", [("7.5 m", 1350)]),
        ("Alimento para perro", [("2 kg", 3490), ("8 kg", 11900)]),
        ("Alimento para gato", [("1.5 kg", 3690)]),
        ("Cinta adhesiva", [("1 unidad", 750)]),
    ]),
}
