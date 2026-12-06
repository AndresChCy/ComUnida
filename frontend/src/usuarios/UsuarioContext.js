import { createContext, useContext } from 'react';

export const UsuarioContext = createContext(null);

// { id, nombre, iniciales, cambiarUsuario(id) }
export function useUsuario() {
  const valor = useContext(UsuarioContext);

  if (valor === null) {
    throw new Error('useUsuario debe usarse dentro de <UsuarioProvider>');
  }

  return valor;
}
