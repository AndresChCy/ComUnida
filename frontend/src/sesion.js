// Sesión del navegador: JWT que entrega el gateway (POST /auth/login) + datos básicos del perfil.
//
// Se guarda en sessionStorage y no en localStorage: sobrevive a la ida y vuelta a Webpay (misma pestaña),
// pero se descarta al cerrar la pestaña. El token dura 30 min y NO se renueva: al vencer hay que volver
// a iniciar sesión (ver `msHastaExpirar` y el manejo de 401 en api.js).

const TOKEN_KEY = 'comunida_token';
const USER_KEY = 'comunida_user';

function leer(clave) {
  try {
    return sessionStorage.getItem(clave);
  } catch {
    return null;
  }
}

function escribir(clave, valor) {
  try {
    sessionStorage.setItem(clave, valor);
  } catch {
    // Almacenamiento no disponible (modo privado estricto): la sesión vive solo en esta carga de página.
  }
}

function borrar(clave) {
  try {
    sessionStorage.removeItem(clave);
  } catch {
    // nada que borrar
  }
}

// Payload (claims) de un JWT, sin verificar la firma: la validación real la hace el gateway.
export function decodificarJwt(token) {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(base64));
  } catch {
    return null;
  }
}

// Milisegundos que le quedan al token (Infinity si no declara `exp`, 0 si ya venció o no es legible).
export function msHastaExpirar(token) {
  if (!token) return 0;
  const exp = decodificarJwt(token)?.exp;
  if (!exp) return Number.POSITIVE_INFINITY;
  return Math.max(exp * 1000 - Date.now(), 0);
}

export const getToken = () => leer(TOKEN_KEY);

export function guardarSesion({ token, user }) {
  escribir(TOKEN_KEY, token);
  escribir(USER_KEY, JSON.stringify(user));
}

export function limpiarSesion() {
  borrar(TOKEN_KEY);
  borrar(USER_KEY);
}

function leerUsuario() {
  try {
    return JSON.parse(leer(USER_KEY) || 'null');
  } catch {
    return null;
  }
}

// Sesión guardada y vigente, o null (y se limpia si el token ya venció).
export function leerSesion() {
  const token = getToken();
  const user = leerUsuario();
  if (!token || !user?.id || msHastaExpirar(token) <= 5000) {
    limpiarSesion();
    return null;
  }
  return { token, user };
}

export const getCurrentUserId = () => leerSesion()?.user.id ?? null;

// Datos mínimos de la persona para la interfaz, a partir de GET /users/me.
export function usuarioDesdePerfil(perfil) {
  const nombre = `${perfil.first_name ?? ''} ${perfil.last_name ?? ''}`.trim();
  return { id: perfil.id, email: perfil.email, nombre: nombre || perfil.email, esAdmin: !!perfil.is_superuser };
}
