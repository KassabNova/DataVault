---
title: Repreciar
group: Inventario
order: 5
summary: Revisar cada semana los precios que quedaron lejos del mercado.
routes: /tienda/repreciar
---
Cada noche (20:00) el sistema compara el **precio de la tienda** de cada producto y carta en existencia con su **precio sugerido** (mercado × el margen de la tienda, con IVA y redondeo). Si la diferencia pasa del límite que puso el dueño (por ejemplo 10 % y $10), aparece en **🏷️ Repreciar**.

## Qué muestra cada fila
- **Actual**: el precio que tiene hoy en el anaquel.
- **Sugerido**: el precio que debería tener con el mercado de hoy.
- **Diferencia**: ▲ en rojo = estás **abajo** del mercado (lo vendes barato); ▼ en amarillo = estás **arriba** (puede no venderse).
- **Mercado (día)**: cuánto cambió el mercado desde ayer. Un salto enorme en un día puede ser un error de la fuente: revísalo antes de aceptar.

## Qué hacer
1. Revisa la lista, de preferencia el **lunes**.
2. **Aceptar** cambia el precio al sugerido. Puedes seleccionar varias filas y **Aceptar seleccionados**, o **Aceptar todos**.
3. **Ignorar** la esconde hasta la próxima revisión nocturna; si sigue lejos, vuelve a aparecer.
4. **Reimprime la etiqueta** de cada producto sellado o accesorio que cambió (guía *Imprimir etiquetas*). Las cartas sueltas en carpeta no llevan etiqueta de precio por pieza; si cambian de nivel, el Resumen avisa «Carpetas por actualizar».

> **Ojo con bajar precios de lo que acaba de llegar:** si pagaste caro el producto, confirma con el dueño antes de aceptar un precio por debajo del costo.
