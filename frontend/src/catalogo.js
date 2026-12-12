import { useEffect, useState } from 'react';
import { apiGet } from './api';
import { getToken } from './sesion';
import { mejorOferta, precioUnidadEstimado } from './precios';
import { imagenProducto } from './imagenes';

// Catálogo de productos comprables (GET /catalog, solo lectura y con sesión). Cada producto trae su proveedor
// y sus ofertas de lote. Se pide una vez por sesión: los precios que valen son los que el backend guarda al
// crear el pedido (`unit_price` en cada línea), así que no hace falta refrescarlo.
const PAGINA = 500; // máximo que admite el endpoint
let cache = null; // { token, productos }

const numero = (valor) => (valor == null ? null : Number(valor));

function normalizar(producto) {
  const offers = (producto.offers || []).map((oferta) => ({
    ...oferta,
    quantity: Number(oferta.quantity),
    unit_content: numero(oferta.unit_content),
    total_price: Number(oferta.total_price),
  }));
  const oferta = mejorOferta(offers);
  // Sin una oferta cobrable en CLP el pedido no se podría pagar: no se ofrece para comprar.
  if (!oferta) return null;
  // Metas prefijadas: cada lote que publica el proveedor (y se puede cobrar en CLP) es una meta posible,
  // de menor a mayor. La meta del pedido es exactamente la cantidad de unidades de ese lote.
  const lotes = offers
    .filter((o) => precioUnidadEstimado(o) != null)
    .sort((a, b) => a.quantity - b.quantity || a.total_price - b.total_price);
  return {
    id: producto.id,
    name: producto.name,
    brand: producto.brand,
    description: producto.description,
    category: producto.category || 'Otros',
    supplier: producto.supplier,
    offers,
    lotes,
    oferta, // la de menor precio por unidad: meta que se propone por defecto
    precioUnidad: precioUnidadEstimado(oferta),
    imagen: imagenProducto(producto.name),
  };
}

async function pedirCatalogo() {
  const todos = [];
  for (let offset = 0; ; offset += PAGINA) {
    const pagina = await apiGet(`/catalog?limit=${PAGINA}&offset=${offset}`);
    todos.push(...pagina);
    if (pagina.length < PAGINA) break;
  }
  return todos.map(normalizar).filter(Boolean);
}

export function useCatalogo() {
  const token = getToken();
  const [estado, setEstado] = useState(() => (cache?.token === token ? { productos: cache.productos, error: '' } : null));

  useEffect(() => {
    if (cache?.token === token) return undefined;
    let activo = true;
    pedirCatalogo()
      .then((productos) => {
        cache = { token, productos };
        if (activo) setEstado({ productos, error: '' });
      })
      .catch((e) => {
        if (activo) setEstado({ productos: [], error: e.message });
      });
    return () => {
      activo = false;
    };
  }, [token]);

  return { productos: estado?.productos ?? [], cargando: estado === null, error: estado?.error ?? '' };
}
