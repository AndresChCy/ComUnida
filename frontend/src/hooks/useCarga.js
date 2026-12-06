import { useEffect, useRef, useState } from 'react';

// Carga datos asíncronos y los mantiene al día.
//
//   const { datos, error, cargando, recargar } = useCarga(
//     () => listarComunidades(),
//     [dep1, dep2],        // se vuelve a cargar cuando cambian
//   );
//
// `datos` conserva el último valor mientras se recarga, para que la pantalla no
// parpadee tras una acción (participar, cambiar estado...). `cargando` es
// verdadero en la primera carga y en cada recarga.
export function useCarga(cargar, dependencias = []) {
  const [recarga, setRecarga] = useState(0);
  const [resultado, setResultado] = useState({ clave: null, datos: null, error: null });
  const cargarRef = useRef(cargar);

  useEffect(() => {
    cargarRef.current = cargar;
  });

  const clave = `${JSON.stringify(dependencias)}#${recarga}`;

  useEffect(() => {
    let cancelado = false;

    cargarRef
      .current()
      .then((datos) => {
        if (!cancelado) setResultado({ clave, datos, error: null });
      })
      .catch((error) => {
        if (!cancelado) setResultado((previo) => ({ clave, datos: previo.datos, error }));
      });

    return () => {
      cancelado = true;
    };
  }, [clave]);

  const actual = resultado.clave === clave;

  return {
    datos: resultado.datos,
    error: actual ? resultado.error : null,
    cargando: !actual,
    recargar: () => setRecarga((n) => n + 1),
  };
}
