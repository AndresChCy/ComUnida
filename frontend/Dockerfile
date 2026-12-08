# Contenedor de desarrollo del frontend de ComUnida (React + Vite).
# Vite 8 requiere Node 20.19+ o 22.12+.
FROM node:22-alpine

WORKDIR /app

# Instalar dependencias primero para aprovechar la caché de Docker:
# solo se reinstalan si cambian package.json o package-lock.json.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

# --host 0.0.0.0 permite acceder al servidor de Vite desde fuera del contenedor.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
