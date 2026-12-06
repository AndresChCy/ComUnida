// Catálogo de prueba (estático).
//
// El backend todavía no tiene productos ni proveedores, así que el catálogo vive
// aquí. Cada producto:
//   - tiene UNA unidad de medida fija (`unidad`: UNIT, KG, G, L o ML);
//   - ofrece metas prehechas por el proveedor (`metas`), cada una con el precio
//     unitario al por mayor que se obtiene al alcanzarla.
// Quien crea un pedido elige un producto y una de sus metas; no puede inventar
// otra. Al crear el pedido, la meta y la unidad viajan a la API (`goal_amount`,
// `unit`) y el resto (producto, proveedor, precio) se guarda en la descripción.
//
// Cuando exista un servicio de catálogo, basta con reemplazar este archivo por
// llamadas a la API (conservando esta misma forma de datos).

export const PROVEEDORES = {
  biobio: 'Mayorista Biobío',
  aromos: 'Distribuidora Los Aromos',
  itata: 'Agrícola del Itata',
};

export const CATEGORIAS = ['Despensa', 'Aseo', 'Bebidas'];

// precioNormal: precio de referencia en comercio minorista (CLP por unidad).
// metas[].precio: CLP por unidad al alcanzar `cantidad`.
export const CATALOGO = [
  {
    id: 'arroz',
    nombre: 'Arroz grado 1',
    formato: 'Paquete de 1 kg',
    categoria: 'Despensa',
    proveedor: PROVEEDORES.biobio,
    unidad: 'KG',
    precioNormal: 1790,
    metas: [
      { cantidad: 50, precio: 1450 },
      { cantidad: 100, precio: 1380 },
      { cantidad: 250, precio: 1290 },
    ],
  },
  {
    id: 'lenteja',
    nombre: 'Lenteja pardina',
    formato: 'Paquete de 1 kg',
    categoria: 'Despensa',
    proveedor: PROVEEDORES.itata,
    unidad: 'KG',
    precioNormal: 2690,
    metas: [
      { cantidad: 40, precio: 2240 },
      { cantidad: 100, precio: 2090 },
      { cantidad: 200, precio: 1950 },
    ],
  },
  {
    id: 'harina',
    nombre: 'Harina sin polvos de hornear',
    formato: 'Saco de 25 kg',
    categoria: 'Despensa',
    proveedor: PROVEEDORES.biobio,
    unidad: 'KG',
    precioNormal: 1190,
    metas: [
      { cantidad: 100, precio: 890 },
      { cantidad: 250, precio: 820 },
      { cantidad: 500, precio: 760 },
    ],
  },
  {
    id: 'azucar',
    nombre: 'Azúcar granulada',
    formato: 'Saco de 25 kg',
    categoria: 'Despensa',
    proveedor: PROVEEDORES.aromos,
    unidad: 'KG',
    precioNormal: 1390,
    metas: [
      { cantidad: 100, precio: 1050 },
      { cantidad: 250, precio: 990 },
    ],
  },
  {
    id: 'aceite',
    nombre: 'Aceite de maravilla',
    formato: 'Bidón de 5 L',
    categoria: 'Despensa',
    proveedor: PROVEEDORES.aromos,
    unidad: 'L',
    precioNormal: 2890,
    metas: [
      { cantidad: 20, precio: 2390 },
      { cantidad: 60, precio: 2250 },
      { cantidad: 120, precio: 2140 },
    ],
  },
  {
    id: 'cafe',
    nombre: 'Café de grano tostado',
    formato: 'Bolsa de 1 kg',
    categoria: 'Bebidas',
    proveedor: PROVEEDORES.itata,
    unidad: 'KG',
    precioNormal: 14900,
    metas: [
      { cantidad: 10, precio: 12500 },
      { cantidad: 25, precio: 11800 },
      { cantidad: 50, precio: 10900 },
    ],
  },
  {
    id: 'detergente',
    nombre: 'Detergente líquido',
    formato: 'Bidón de 3 L',
    categoria: 'Aseo',
    proveedor: PROVEEDORES.aromos,
    unidad: 'UNIT',
    precioNormal: 4990,
    metas: [
      { cantidad: 20, precio: 3900 },
      { cantidad: 40, precio: 3590 },
      { cantidad: 80, precio: 3300 },
    ],
  },
  {
    id: 'papel',
    nombre: 'Papel higiénico',
    formato: 'Pack de 48 rollos',
    categoria: 'Aseo',
    proveedor: PROVEEDORES.biobio,
    unidad: 'UNIT',
    precioNormal: 17990,
    metas: [
      { cantidad: 30, precio: 14900 },
      { cantidad: 60, precio: 13900 },
      { cantidad: 120, precio: 12900 },
    ],
  },
];

export const productoPorId = (id) => CATALOGO.find((producto) => producto.id === id);

export const ahorroPorcentaje = (producto, meta) =>
  Math.round((1 - meta.precio / producto.precioNormal) * 100);
