// Cliente del API Gateway de ComUnida (único punto de entrada del backend).
// Referencia: backend/services/gateway/docs/GUIA.md y openapi.yaml.
//
//  * Todas las rutas de negocio cuelgan de `${API_BASE}` (= <gateway>/api/v1).
//  * Salvo registro y login (públicos), cada llamada lleva `Authorization: Bearer <token>`.
//  * «Quién soy» sale del token: nunca se envían `user_id`, `created_by` ni `acting_user_id`.
//  * El único cuerpo que no es JSON es el del login (formulario `username` + `password`).

import { getToken } from './sesion';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');

// Códigos estables del gateway y de Users (en MAYÚSCULAS) → mensaje para la persona.
const MENSAJES = {
  LOGIN_BAD_CREDENTIALS: 'Correo o contraseña incorrectos.',
  LOGIN_USER_NOT_VERIFIED: 'Debes verificar tu correo antes de iniciar sesión.',
  REGISTER_USER_ALREADY_EXISTS: 'Ya existe una cuenta con ese correo.',
  USER_RUT_ALREADY_EXISTS: 'Ya existe una cuenta con ese RUT.',
  REGISTER_INVALID_PASSWORD: 'La contraseña no es válida',
  USER_ALREADY_EXISTS: 'Ese correo ya pertenece a otra cuenta.',
  INVALID_PASSWORD: 'La contraseña no es válida',
  MISSING_TOKEN: 'Tu sesión expiró. Inicia sesión nuevamente.',
  INVALID_TOKEN: 'Tu sesión expiró. Inicia sesión nuevamente.',
  ADMIN_REQUIRED: 'Esta acción es solo para administradores de la plataforma.',
  ADMIN_NOT_CONFIGURED: 'La administración no está configurada en este despliegue.',
  USERS_UNAVAILABLE: 'El servicio de cuentas no está disponible por ahora. Inténtalo en unos instantes.',
  UPSTREAM_UNAVAILABLE: 'Un servicio interno no está disponible por ahora. Inténtalo en unos instantes.',
  UPSTREAM_TIMEOUT: 'El servidor tardó demasiado en responder. Inténtalo de nuevo.',
  PAYLOAD_TOO_LARGE: 'Los datos enviados son demasiado grandes.',
  NOT_FOUND: 'No se encontró lo que buscas.',
};

export class ApiError extends Error {
  constructor(message, { status = 0, code = null, requestId = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

// `detail` puede ser texto (código o mensaje), objeto `{code, reason}` o lista de errores de validación.
function interpretarDetalle(detail) {
  if (typeof detail === 'string') return { code: MENSAJES[detail] ? detail : null, message: MENSAJES[detail] || detail };
  if (Array.isArray(detail)) {
    const message = detail
      .map((e) => {
        const campo = (e.loc || []).filter((p) => p !== 'body').join('.');
        return campo ? `${campo}: ${e.msg}` : e.msg;
      })
      .join(' · ');
    return { code: 'VALIDATION_ERROR', message };
  }
  if (detail && typeof detail === 'object') {
    const base = MENSAJES[detail.code] || detail.code || '';
    return { code: detail.code || null, message: detail.reason ? `${base}: ${detail.reason}` : base };
  }
  return { code: null, message: '' };
}

let alNoAutorizado = null;

// App registra aquí qué hacer ante un 401 (cerrar sesión y volver al login).
export function setUnauthorizedHandler(fn) {
  alNoAutorizado = fn;
}

export async function api(path, { method = 'GET', json, form, headers, auth = true, token, signal } = {}) {
  const cabeceras = { Accept: 'application/json', ...headers };
  let body;

  if (json !== undefined) {
    cabeceras['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    cabeceras['Content-Type'] = 'application/x-www-form-urlencoded';
    body = new URLSearchParams(form);
  }

  const jwt = token ?? (auth ? getToken() : null);
  if (jwt) cabeceras.Authorization = `Bearer ${jwt}`;

  let respuesta;
  try {
    respuesta = await fetch(`${API_BASE}${path}`, { method, headers: cabeceras, body, signal });
  } catch (e) {
    if (e?.name === 'AbortError') throw e;
    throw new ApiError('No se pudo conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.', { code: 'NETWORK' });
  }

  const requestId = respuesta.headers.get('X-Request-ID');
  const datos = respuesta.status === 204 ? null : await respuesta.json().catch(() => null);

  if (respuesta.ok) return datos;

  const { code, message } = interpretarDetalle(datos?.detail);
  let texto = message || `Error HTTP ${respuesta.status}`;

  if (respuesta.status === 429) {
    const espera = Number(respuesta.headers.get('Retry-After'));
    texto = `Demasiados intentos. ${espera > 0 ? `Espera ${espera} segundos e inténtalo` : 'Inténtalo'} de nuevo.`;
  }
  // El X-Request-ID es lo primero que se pide al reportar un problema.
  if (respuesta.status >= 500 && requestId) texto = `${texto} (ref. ${requestId})`;
  if (respuesta.status >= 400) console.warn(`[API ${respuesta.status}] ${method} ${path}`, { requestId, detail: datos?.detail });

  // 401 con sesión: el token venció o no vale (no hay renovación: hay que iniciar sesión otra vez).
  if (respuesta.status === 401 && jwt && auth) alNoAutorizado?.();

  throw new ApiError(texto, { status: respuesta.status, code, requestId });
}

export const apiGet = (path, opciones) => api(path, opciones);
export const apiPost = (path, json, opciones) => api(path, { ...opciones, method: 'POST', json });
export const apiPatch = (path, json, opciones) => api(path, { ...opciones, method: 'PATCH', json });
export const apiDelete = (path, opciones) => api(path, { ...opciones, method: 'DELETE' });
