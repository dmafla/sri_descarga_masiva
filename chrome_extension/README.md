# SRI Downloader Helper

Extensión Chrome para automatizar la descarga de XML y PDF desde la página autenticada de comprobantes recibidos del SRI.

## Qué hace esta Extensión

- Detecta filas visibles en `comprobantesRecibidos.jsf`
- Hace clic secuencial sobre enlaces `XML`, `PDF` o ambos
- Puede avanzar por paginación si la tabla tiene más páginas
- Permite detener la automatización desde el popup

## Instalación

1. Abre `chrome://extensions`
2. Activa `Modo de desarrollador`
3. Pulsa `Cargar descomprimida`
4. Selecciona la carpeta:
   `C:\codex\sri_descarga_masiva\chrome_extension`

## Uso

1. Inicia sesión en el portal del SRI
2. Ve a `Facturación Electrónica` luego a `Comprobantes electrónicos recibidos`
3. Selecciona el rango de tu búsqueda, Mes y Año. En días escoge: `Todos`
4. Ejecuta la consulta para que la tabla quede visible [Click en Consultar]
5. Abre la extensión
6. Elige `XML`, `PDF` o ambos
7. Ajusta el tiempo de espera entre clics si hace falta
8. Pulsa `Iniciar`

## Notas importantes

- Chrome puede pedir permiso para descargas múltiples desde el sitio del SRI
- Debes habilitar la Navegación segura, si no es así, actívala en modo `recomendado`
- Esta versión trabaja sobre la tabla visible en tu sesión autenticada
- No reemplaza el WS del SRI; automatiza el portal web
- Si acabas de instalar la extensión y el popup no detecta la página, recarga la pestaña del SRI
