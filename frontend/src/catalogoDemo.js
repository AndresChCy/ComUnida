// Catálogo temporal de demostración. Los IDs son referencias opacas:
// Orders los almacena, pero no intenta resolverlos ni valida su existencia.
export const productosDemo = [
  { id: 'prod-demo-001', nombre: 'Arroz grado 1', marca: 'Demo Alimentos', unidad: 'KG', precioReferencial: 1490 },
  { id: 'prod-demo-002', nombre: 'Aceite vegetal', marca: 'Demo Alimentos', unidad: 'L', precioReferencial: 2190 },
  { id: 'prod-demo-003', nombre: 'Azúcar granulada', marca: 'Demo Alimentos', unidad: 'KG', precioReferencial: 1290 },
  { id: 'prod-demo-004', nombre: 'Harina sin polvos', marca: 'Demo Alimentos', unidad: 'KG', precioReferencial: 990 },
  { id: 'prod-demo-005', nombre: 'Porotos negros', marca: 'Demo Alimentos', unidad: 'KG', precioReferencial: 2490 },
  { id: 'prod-demo-006', nombre: 'Leche entera', marca: 'Demo Lácteos', unidad: 'L', precioReferencial: 1190 },
];

export const buscarProductoDemo = (id) =>
  productosDemo.find((producto) => producto.id === id) || {
    id, nombre: `Producto de catálogo (${id})`, marca: 'Sin resolver', unidad: 'UNIT', precioReferencial: null,
  };
