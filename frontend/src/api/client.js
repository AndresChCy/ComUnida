// Cliente HTTP mínimo para la API de Community Shopping.
//
// Por defecto las llamadas son relativas (/api/v1/...) y el servidor de
// desarrollo de Vite las reenvía a la API (ver vite.config.js), así que no hay
// problemas de CORS ni URLs fijas. Si defines VITE_API_URL, se usa esa URL base
// (p. ej. VITE_API_URL=http://localhost:8000).

const BASE_URL = (import.meta.env?.VITE_API_URL ?? '').replace(/\/+$/, '');

export const API_URL = `${BASE_URL}/api/v1`;

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Error ${status}`);
    this.name = 'ApiError';
    this.status = status; // 0 = no hubo respuesta (red caída, API apagada)
    this.detail = detail; // texto informativo del servidor (en inglés)
  }
}

// FastAPI responde {detail: "texto"} en errores de negocio y
// {detail: [{loc, msg}, ...]} en errores de validación (422).
function textoDelDetalle(detail) {
  if (typeof detail === 'string') return detail;
  if (!Array.isArray(detail)) return '';

  return detail
    .map(({ loc = [], msg }) => {
      const campo = loc.filter((parte) => parte !== 'body').join('.');
      return campo ? `${campo}: ${msg}` : msg;
    })
    .join('; ');
}

async function solicitar(metodo, ruta, cuerpo) {
  let respuesta;

  try {
    respuesta = await fetch(`${API_URL}${ruta}`, {
      method: metodo,
      headers: cuerpo === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    });
  } catch {
    throw new ApiError(0, '');
  }

  if (!respuesta.ok) {
    let detalle = '';

    try {
      detalle = textoDelDetalle((await respuesta.json()).detail);
    } catch {
      // Cuerpo vacío o que no es JSON (p. ej. error del proxy): sin detalle.
    }

    throw new ApiError(respuesta.status, detalle);
  }

  return respuesta.status === 204 ? null : respuesta.json();
}

export const get = (ruta) => solicitar('GET', ruta);
export const post = (ruta, cuerpo) => solicitar('POST', ruta, cuerpo);
export const patch = (ruta, cuerpo) => solicitar('PATCH', ruta, cuerpo);
export const del = (ruta) => solicitar('DELETE', ruta);

// El contrato pide decidir por el código de estado, no por el texto del
// servidor. Estos son los mensajes (en español) que ve la persona usuaria; el
// texto original del servidor se conserva como detalle secundario.
export function describirError(error) {
  if (!(error instanceof ApiError)) {
    return { titulo: 'Ocurrió un error inesperado.', detalle: error?.message ?? '' };
  }

  const { status, detail } = error;

  const titulos = {
    0: 'No se pudo conectar con el servidor. ¿Está en marcha la API?',
    403: 'No tienes permiso para realizar esta acción.',
    404: 'No se encontró lo que buscabas.',
    409: 'La acción no se puede realizar con el estado actual.',
    422: 'Hay datos que no son válidos.',
    501: 'El servicio de usuarios aún no está disponible en el servidor. En desarrollo, actívalo con USERS_SERVICE_MODE=stub.',
  };

  const titulo =
    titulos[status] ??
    (status >= 500
      ? 'El servidor no respondió correctamente. Revisa que la API esté en marcha.'
      : `Error inesperado (${status}).`);

  return { titulo, detalle: detail };
}
