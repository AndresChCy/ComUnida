import { useMemo, useState } from 'react';
import { UsuarioContext } from './UsuarioContext';
import {
  USUARIO_POR_DEFECTO,
  esUuid,
  inicialesDeUsuario,
  nombreDeUsuario,
} from './usuariosDemo';

const CLAVE_ALMACENAMIENTO = 'comunida.usuarioId';

function leerUsuarioGuardado() {
  try {
    const guardado = localStorage.getItem(CLAVE_ALMACENAMIENTO);
    return guardado && esUuid(guardado) ? guardado : USUARIO_POR_DEFECTO;
  } catch {
    return USUARIO_POR_DEFECTO; // almacenamiento no disponible (modo privado, etc.)
  }
}

// Mientras no exista el microservicio Users, "quién soy" es solo un UUID que se
// envía a la API. Se recuerda en el navegador y se puede cambiar desde la
// cabecera para simular distintas personas.
export function UsuarioProvider({ children }) {
  const [usuarioId, setUsuarioId] = useState(leerUsuarioGuardado);

  const valor = useMemo(
    () => ({
      id: usuarioId,
      nombre: nombreDeUsuario(usuarioId),
      iniciales: inicialesDeUsuario(usuarioId),
      cambiarUsuario: (nuevoId) => {
        const id = nuevoId.trim().toLowerCase();

        if (!esUuid(id)) return false;

        try {
          localStorage.setItem(CLAVE_ALMACENAMIENTO, id);
        } catch {
          // Si no se puede guardar, el cambio sigue valiendo en esta sesión.
        }

        setUsuarioId(id);
        return true;
      },
    }),
    [usuarioId],
  );

  return <UsuarioContext.Provider value={valor}>{children}</UsuarioContext.Provider>;
}
