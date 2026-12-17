---
name: youtube-monetization-crm
description: Use when designing or operating a YouTube monetization CRM/pipeline: stages, data model, revenue streams, sponsorship and affiliate tracking, KPIs, weekly reviews and n8n automation. Triggers on "CRM YouTube", "monetización", "patrocinios", "afiliados", "producto digital", "pipeline de contenido", "RPM", "ingresos del canal", "media kit".
---

# CRM de Monetización para YouTube

Objetivo: que cada video sea una pieza de un sistema comercial, no un experimento aislado. El CRM conecta **contenido → audiencia → oferta → ingresos**.

## 1. Pipeline de 7 etapas

```
1. IDEA          → hipótesis de video con keyword y ángulo
2. VALIDADA      → demanda y competencia comprobadas
3. GUION         → título, gancho, estructura y CTA listos
4. PRODUCCIÓN    → grabado, editado, miniatura y SEO
5. PUBLICADO     → en vivo, con playlist y pantalla final
6. TRACCIÓN      → métricas de 7/28 días capturadas
7. MONETIZADO    → ingresos atribuidos (ads, afiliado, producto, sponsor)
```

Cada etapa tiene un responsable, una fecha y un criterio de salida. Si un video lleva más de 14 días en "GUION", se cancela o se reprograma.

## 2. Modelo de datos (tablas)

### `Nichos`
| Campo | Tipo | Uso |
|-------|------|-----|
| nombre | string | Nombre del micronicho |
| macroTema | string | Tema padre |
| avatar | string | A quién sirve |
| problema | string | Dolor principal |
| score | number | 0-100 según la skill de estrategia |
| cpmEstimado | number | CPM orientativo |
| modeloNegocio | string | ads / afiliado / producto / servicio / mixto |
| estado | string | explorando / elegido / descartado |

### `Ideas`
| Campo | Tipo | Uso |
|-------|------|-----|
| nichoId | number | Relación con `Nichos.id` |
| titulo | string | Título propuesto |
| angulo | string | error, tutorial, comparación... |
| keyword | string | Búsqueda principal |
| prioridad | number | 1-5 |
| estado | string | idea / guion / produccion / publicado |

### `Videos`
| Campo | Tipo | Uso |
|-------|------|-----|
| ideaId | number | Relación con `Ideas.id` |
| tituloFinal | string | Título publicado |
| url | string | Enlace al video |
| fechaPublicacion | string | ISO date |
| duracion | number | Segundos |
| miniatura | string | URL o ruta |
| guion_object | string | JSON del guion |
| seo_object | string | JSON del SEO |

### `Metricas`
| Campo | Tipo | Uso |
|-------|------|-----|
| videoId | number | Relación con `Videos.id` |
| fecha | string | ISO date de la medición |
| vistas | number | Vistas totales |
| ctr | number | % |
| retencion | number | % |
| suscriptores | number | Ganados |
| ingresos | number | USD del periodo |

### `Monetizacion`
| Campo | Tipo | Uso |
|-------|------|-----|
| videoId | number | Video que originó el ingreso |
| tipo | string | ads / afiliado / producto / sponsor / servicio |
| oferta | string | Nombre de la oferta |
| ingresos | number | USD |
| fecha | string | ISO date |
| estado | string | pendiente / cobrado |

## 3. Escalera de ofertas

Orden recomendado (de menor a mayor esfuerzo):

1. **AdSense** (pasivo, llega con YPP).
2. **Afiliados** (desde el día 1; productos que ya usa el avatar).
3. **Imán de leads** (checklist, plantilla, calculadora) → email.
4. **Producto digital** (curso corto, plantillas, comunidad).
5. **Servicio** (consultoría, done-for-you) para tickets altos.
6. **Patrocinios** (cuando hay audiencia y datos).

Regla: no lances un producto nuevo hasta validar la demanda con una lista de espera o preventa.

## 4. Patrocinios

- **Media kit** con: nicho, avatar, métricas (vistas medianas, retención, CTR, países), formatos y precios.
- Tarifa orientativa: `CPM del nicho × vistas esperadas / 1000 × 3-5` (integración dedicada).
- Prospecta 20 marcas por mes; personaliza el primer párrafo.
- Contrato mínimo: entregables, fechas, exclusividad, uso del material, pago (50% anticipo).
- Divulga siempre la relación comercial (FTC / políticas de YouTube).

## 5. Afiliados

- Elige productos que el avatar ya compraría.
- Un enlace por video, en la descripción y en el comentario fijado.
- Mide clics y conversión; descarta lo que no convierta en 30 días.
- Nunca recomiendes algo que no hayas probado.

## 6. KPIs y fórmulas

| KPI | Fórmula | Meta inicial |
|-----|---------|--------------|
| CTR | clics / impresiones | ≥ 4-6% |
| Retención media | duración vista / duración video | ≥ 40-50% |
| RPM | ingresos / vistas × 1000 | según nicho |
| Conversión a lead | leads / visitas | ≥ 2-5% |
| Ingreso por video | ingresos atribuidos / videos publicados | creciente mes a mes |
| LTV | ingreso medio por suscriptor activo | según oferta |

## 7. Ritual de revisión

**Semanal (30 min)**
- Videos publicados vs. planificados.
- CTR y retención de los 3 últimos videos.
- Ingresos por tipo y oferta.
- Siguiente acción concreta por video estancado.

**Mensual (90 min)**
- RPM y ingreso por video.
- Nicho: ¿seguir, ajustar o cambiar? (solo con 30+ videos de datos).
- Oferta: ¿lanzar, mejorar o retirar?
- 20 prospectos de patrocinio contactados.

## 8. Mapa de automatización en n8n

| Workflow | Trigger | Salida |
|----------|---------|--------|
| Radar de Micronicos | formulario/webhook con macro-tema | 10 micronichos puntuados en `Nichos` |
| Fábrica de Ideas | nicho elegido | 30 ideas + calendario en `Ideas` |
| Productor de Video | idea | guion + SEO + miniaturas en `Videos` |
| Registro de Métricas | formulario semanal | fila en `Metricas` |
| Reporte Semanal | schedule lunes 8:00 | resumen + acciones por email |
| CRM de Monetización | cambio de estado | alerta y siguiente tarea |

## 9. Cumplimiento

- Divulga afiliados y patrocinios de forma clara.
- No uses contenido reutilizado sin transformación real.
- Evita promesas médicas, financieras o de resultados garantizados.
- Respeta derechos de música, imágenes y marcas.
- Guarda pruebas de los resultados que afirmas.

## 10. Checklist de salida

- [ ] Pipeline de 7 etapas definido.
- [ ] 5 tablas creadas y relacionadas por id.
- [ ] 1 oferta por cada eslabón de la escalera.
- [ ] Media kit listo.
- [ ] Panel semanal de KPIs.
- [ ] 20 prospectos de patrocinio identificados.
- [ ] Disclosure de afiliados/patrocinios visible.
