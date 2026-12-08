import { useEffect, useState } from 'react';
import { apiGet } from './api';

// Catálogo de productos del backend (GET /products). Se pide una sola vez por
// sesión de la página: los precios que importan son los que el servidor guarda
// al crear el pedido, así que no hace falta refrescarlo.
let cache = null;

export function useCatalogo() {
  const [estado, setEstado] = useState(() => (cache ? { productos: cache, error: '' } : null));

  useEffect(() => {
    if (cache) return undefined;
    let activo = true;
    apiGet('/products')
      .then((lista) => { cache = lista; if (activo) setEstado({ productos: lista, error: '' }); })
      .catch((e) => { if (activo) setEstado({ productos: [], error: e.message }); });
    return () => { activo = false; };
  }, []);

  return { productos: estado?.productos ?? [], cargando: estado === null, error: estado?.error ?? '' };
}
