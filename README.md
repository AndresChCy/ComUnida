# ComUnida
Sistema de compras mayoristas para comunidades

# Estructura del proyecto

Esquema conceptual del proyecto, la carpeta infraestructure se utiliza para presunta subida a AWS del sistema.

```text
compras-comunitarias/
│
├── backend/
│   ├── services/
│   │   ├── community_shopping/
│   │   │   ├── src/
│   │   │   │   ├── api/
│   │   │   │   ├── schemas/
│   │   │   │   ├── models/
│   │   │   │   ├── services/
│   │   │   │   ├── repositories/
│   │   │   │   ├── main.py
│   │   │   │   └── handler.py
│   │   │   ├── tests/
│   │   │   └── requirements.txt
│   │   │
│   │   └── pagos/
│   │       ├── src/
│   │       ├── tests/
│   │       └── requirements.txt
│   │
│   └── shared/
│
├── infrastructure/
│   
├── frontend/
│
├── docs/
│
├── .gitignore
└── README.md

```
---