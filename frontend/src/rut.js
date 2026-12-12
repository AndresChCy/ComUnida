// Validación del RUT chileno (módulo 11). El gateway lo valida de nuevo y lo normaliza a «12345678-5»;
// aquí solo se evita un viaje al servidor por un error de tipeo. Acepta con o sin puntos y guion.
export function validarRut(valor) {
  const limpio = String(valor ?? '').replace(/[.\-\s]/g, '').toUpperCase();
  if (!/^\d{7,8}[\dK]$/.test(limpio)) return false;

  const cuerpo = limpio.slice(0, -1);
  let suma = 0;
  let factor = 2;
  for (let i = cuerpo.length - 1; i >= 0; i -= 1) {
    suma += Number(cuerpo[i]) * factor;
    factor = factor === 7 ? 2 : factor + 1;
  }
  const resto = 11 - (suma % 11);
  const esperado = resto === 11 ? '0' : resto === 10 ? 'K' : String(resto);
  return limpio.slice(-1) === esperado;
}
