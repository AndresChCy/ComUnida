import { get, post } from './client';

// Las rutas de colección llevan "/" final: así están definidas en el backend
// y evita una redirección 307 de FastAPI.
export const listarComunidades = () => get('/communities/');

export const obtenerComunidad = (comunidadId) => get(`/communities/${comunidadId}`);

export const crearComunidad = ({ nombre, descripcion, ubicacion, creadaPor }) =>
  post('/communities/', {
    name: nombre,
    description: descripcion || null,
    location: ubicacion,
    created_by: creadaPor,
  });

export const listarMiembros = (comunidadId) => get(`/communities/${comunidadId}/members`);

// Solo un ADMIN de la comunidad puede incorporar miembros (`actuaPor`).
export const incorporarMiembro = (comunidadId, { usuarioId, actuaPor, rol }) =>
  post(`/communities/${comunidadId}/members`, {
    user_id: usuarioId,
    acting_user_id: actuaPor,
    role: rol,
  });

export const comunidadesDeUsuario = (usuarioId) => get(`/users/${usuarioId}/communities`);
