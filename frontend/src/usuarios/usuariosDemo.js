// Usuarios de prueba.
//
// El microservicio Users todavía no existe, así que no hay login ni tabla de
// usuarios: una persona usuaria es solo un UUID. Estos son los usuarios que
// siembra `python -m scripts.seed_demo` en el backend (mantén ambas listas
// iguales: backend/services/community_shopping/scripts/seed_demo.py).

export const USUARIOS_DEMO = [
  { id: '00000000-0000-4000-8000-000000000001', nombre: 'Laura Muñoz' },
  { id: '00000000-0000-4000-8000-000000000002', nombre: 'Pedro Soto' },
  { id: '00000000-0000-4000-8000-000000000003', nombre: 'Camila Rojas' },
  { id: '00000000-0000-4000-8000-000000000004', nombre: 'Jorge Fuentes' },
  { id: '00000000-0000-4000-8000-000000000005', nombre: 'Valentina Araya' },
  { id: '00000000-0000-4000-8000-000000000006', nombre: 'Diego Pérez' },
];

export const USUARIO_POR_DEFECTO = USUARIOS_DEMO[0].id;

const FORMATO_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const esUuid = (valor) => FORMATO_UUID.test(valor.trim());

export function nombreDeUsuario(id) {
  return USUARIOS_DEMO.find((usuario) => usuario.id === id)?.nombre ?? `Usuario ${id.slice(0, 8)}`;
}

export function inicialesDeUsuario(id) {
  const demo = USUARIOS_DEMO.find((usuario) => usuario.id === id);

  if (!demo) return id.slice(0, 2).toUpperCase();

  return demo.nombre
    .split(' ')
    .map((palabra) => palabra[0])
    .slice(0, 2)
    .join('');
}
