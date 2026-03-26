## PLAN DE DESARROLLO APP: SRI DESCARGA MASIVA DOCUMENTOS – v1.1

### 1. Objetivo general

Construir una aplicación web para **descarga masiva de comprobantes electrónicos recibidos del SRI**, usando como entrada el archivo TXT descargado desde la consulta de comprobantes recibidos del portal del SRI, y como salida:

- XML descargados y almacenados por corrida
    
- ZIP consolidado de XML
    
- reporte auditable de incidencias
    
- trazabilidad técnica en SQLite
    
- validación XSD y RIDE PDF como capas posteriores, separadas del resultado de descarga
    

La UI principal debe mantener el nombre visible:

**DESCARGA MASIVA FACTURAS SRI**

Tu objetivo original ya recoge bien este alcance funcional y técnico base.

---

### 2. Alcance funcional v1.1

Se mantiene:

- solo **Recibidos**
    
- máximo **100 claves por corrida**
    
- sin scraping
    
- sin automatización del portal web
    
- solo consumo de servicios oficiales del SRI por clave de acceso
    
- backend en FastAPI
    
- frontend ligero
    
- persistencia SQLite
    

Se mejora:

- doble validación de estado SRI
    
- clasificación más fina de resultados
    
- desacople entre “descarga” y “postproceso”
    
- trazabilidad total por clave
    
- UI/UX más clara y más útil para diagnóstico
    

---

### 3. Validación técnica del proceso

El servicio principal sigue siendo `AutorizacionComprobantesOffline`, que recibe la clave de acceso y, cuando la respuesta está autorizada, devuelve el comprobante en el nodo `comprobante`. Eso sigue alineado con la documentación oficial vigente. ([SRI Ecuador](https://cel.sri.gob.ec/comprobantes-electronicos-ws/AutorizacionComprobantesOffline?wsdl=&utm_source=chatgpt.com "https://cel.sri.gob.ec/comprobantes-electronicos-ws/ ..."))

Sin embargo, para una app estable ya no basta con un flujo simple de “consultar y guardar”. La ficha técnica vigente incorpora además servicios de consulta como `ConsultaComprobante`, que sirven para contrastar estados cuando la autorización devuelve respuesta vacía, inconsistente o sin XML recuperable. Por eso, la arquitectura v1.1 debe contemplar dos capas:

- **canal primario:** `AutorizacionComprobantesOffline`
    
- **canal de contraste:** `ConsultaComprobante`
    

Esto no reemplaza el WS principal; sirve para depurar inconsistencias y clasificar mejor la incidencia. ([Sri](https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/29562323-2e76-42f5-abb6-cb7ac542c3c6/FICHA%20TE%CC%81CNICA%20COMPROBANTES%20ELECTRO%CC%81NICOS%20ESQUEMA%20OFFLINE%20Versio%CC%81n%202.32.pdf?utm_source=chatgpt.com "Guía para contribuyentes"))

---

### 4. Hallazgo sobre tu inconsistencia actual

Con la evidencia que compartiste, el problema no parece estar en la validación inicial del TXT. La inconsistencia de descargar menos archivos en el mismo período apunta más a una o varias de estas causas:

- respuestas variables o vacías del WS del SRI
    
- concurrencia demasiado agresiva
    
- parser SOAP/XML insuficiente
    
- guardado parcial o error de persistencia
    
- conteo incorrecto de estados finales
    
- mezcla entre error de descarga y error de postproceso
    

El hecho de que el SRI haya limitado y ajustado comportamientos en consultas y acceso refuerza la hipótesis de intermitencia o sensibilidad operativa del servicio. ([Sri](https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/e9383f68-a515-47a4-ad64-919190ca8c82/BOLET%C3%8DN%20018%20-%20%20AVISO%20SOBRE%20CONSERVACI%C3%93N%20DE%20COMPROBANTES%20ELECTR%C3%93NICOS%20Y%20ACCESO%20A%20SERVICIOS%20DEL%20SRI.pdf?utm_source=chatgpt.com "aviso sobre conservación de comprobantes electrónicos y ..."))

---

### 5. Arquitectura funcional v1.1

#### Fase A. Ingesta y validación

- cargar TXT o TSV
    
- detectar encoding: UTF-8 y fallback Latin-1
    
- validar cabecera
    
- exigir `CLAVE_ACCESO` y `FECHA_EMISION`
    
- validar clave de acceso de 49 dígitos
    
- deduplicar
    
- calcular mes y año por moda de `FECHA_EMISION`
    
- mostrar resumen previo de corrida
    

Esto sigue alineado con tu plan original.

#### Fase B. Preparación de corrida

- generar `run_id`
    
- persistir snapshot del archivo fuente
    
- registrar todas las claves con estado inicial `QUEUED`
    
- guardar metadatos de período, total de claves válidas y total a descargar
    

#### Fase C. Consulta primaria

- consumir `AutorizacionComprobantesOffline`
    
- registrar tiempo de respuesta, HTTP status, SOAP status y mensajes SRI
    
- si viene `AUTORIZADO` y `comprobante`, extraer XML y guardar
    
- si no viene XML o la respuesta es ambigua, no marcar todavía como fallida definitiva
    

#### Fase D. Contraste secundario

- usar `ConsultaComprobante` solo en casos dudosos
    
- reclasificar el documento
    
- distinguir entre:
    
    - autorizado sin XML
        
    - no autorizado
        
    - anulado
        
    - pendiente
        
    - sin datos
        
    - error de transporte
        
    - error de parsing
        

#### Fase E. Postproceso separado

- validación XSD
    
- generación de RIDE PDF
    
- estos estados no afectan el resultado de descarga XML
    

#### Fase F. Cierre

- consolidar métricas
    
- generar ZIP con XML efectivamente guardados
    
- generar reporte CSV de incidencias
    
- exponer diagnóstico final de corrida
    

---

### 6. Máquina de estados recomendada

Aquí está uno de los cambios más importantes de v1.1.

No uses solo `OK` o `FAILED`. Usa una máquina de estados como esta:

- `VALID_KEY`
    
- `QUEUED`
    
- `REQUEST_SENT`
    
- `HTTP_OK`
    
- `SOAP_OK`
    
- `SRI_AUTORIZADO`
    
- `SRI_NO_AUTORIZADO`
    
- `SRI_PENDIENTE`
    
- `SRI_ANULADO`
    
- `SRI_SIN_DATOS`
    
- `XML_EXTRACTED`
    
- `XML_SAVED`
    
- `XSD_OK`
    
- `XSD_ERROR`
    
- `RIDE_OK`
    
- `RIDE_ERROR`
    
- `FINAL_OK`
    
- `FINAL_WITH_ISSUES`
    

Con esto puedes saber con exactitud si el problema estuvo en el SRI, en el parser, en el filesystem o en el postproceso.

---

### 7. Reglas de concurrencia y reintentos

Tu plan original proponía `ThreadPoolExecutor` con default 4 y reintentos. Para v1.1 yo lo cambiaría así:

- workers por defecto: **2**
    
- modo seguro opcional: **1**
    
- máximo recomendado por configuración: **3**
    
- timeout por llamada configurable
    
- backoff exponencial con jitter
    
- micro pausa entre llamadas
    
- reducción automática de concurrencia cuando suban timeouts o respuestas vacías
    

Esto responde mejor al contexto operativo actual del SRI y reduce variabilidad entre corridas. El boletín institucional y los ajustes reportados por el SRI respaldan la necesidad de una estrategia más conservadora. ([Sri](https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/e9383f68-a515-47a4-ad64-919190ca8c82/BOLET%C3%8DN%20018%20-%20%20AVISO%20SOBRE%20CONSERVACI%C3%93N%20DE%20COMPROBANTES%20ELECTR%C3%93NICOS%20Y%20ACCESO%20A%20SERVICIOS%20DEL%20SRI.pdf?utm_source=chatgpt.com "aviso sobre conservación de comprobantes electrónicos y ..."))

---

### 8. Persistencia y modelo de datos v1.1

Tu esquema actual de `runs` y `documents` está bien como base, pero debe ampliarse. Hoy ya contemplas campos útiles como `estado_sri`, `http_status`, `download_status`, `attempts`, `xml_path`, `xsd_valid` y `ride_generated`.

Para v1.1 añade a `documents`:

- `source_row_number`
    
- `sri_ws_used`
    
- `http_elapsed_ms`
    
- `soap_status`
    
- `soap_fault_code`
    
- `soap_fault_string`
    
- `sri_identifier`
    
- `sri_message_type`
    
- `sri_additional_info`
    
- `xml_extracted_ok`
    
- `xml_saved_ok`
    
- `file_write_error`
    
- `raw_response_path`
    
- `classification_final`
    
- `last_attempt_at`
    

Y en `runs`:

- `total_rows`
    
- `total_valid_keys`
    
- `total_unique_keys`
    
- `queued`
    
- `attempted`
    
- `authorized`
    
- `xml_saved`
    
- `transport_errors`
    
- `business_errors`
    
- `postprocess_errors`
    
- `warnings_count`
    

Además, conviene una tabla histórica por `clave_acceso` global para poder detectar si una clave que hoy falla ya fue descargada correctamente antes.

---

### 9. Métricas finales correctas

La UI no debería cerrar la corrida solo con “descargadas” y “fallidas”. Debe mostrar:

- filas del archivo
    
- claves válidas
    
- claves únicas
    
- intentadas
    
- autorizadas
    
- XML guardados
    
- autorizadas sin XML
    
- sin datos SRI
    
- anuladas
    
- no autorizadas
    
- errores de transporte
    
- errores de parsing
    
- errores de XSD
    
- errores de RIDE
    

Así el usuario entiende el lote de verdad y no ve una sola cifra opaca.

---

### 10. Reglas de negocio para el resultado final

Nueva regla v1.1:

- **éxito de descarga** = XML extraído y guardado
    
- **éxito de validación XSD** = estado posterior
    
- **éxito de RIDE** = estado posterior
    

Si el XML se descargó pero falló el RIDE, esa factura **no** debe contarse como fallida de descarga.

---

### 11. Endpoints recomendados v1.1

Se mantienen los tuyos, con una pequeña mejora:

- `GET /`
    
- `POST /validate`
    
- `POST /download`
    
- `GET /progress/{run_id}`
    
- `GET /results/{run_id}`
    
- `GET /download-zip/{run_id}`
    
- `GET /download-report/{run_id}`
    
- `GET /document/{run_id}/{clave}`
    

`/results/{run_id}` te sirve para devolver un resumen limpio y `/document/...` para abrir el detalle técnico de una clave específica.

---

## 12. UI/UX AI-first – versión v1.1

Aquí está la parte que faltaba desarrollar mejor.

La UI actual cumple, pero visualmente se siente como un panel técnico básico. Para esta app conviene un enfoque **AI-first sobrio**, más parecido a una consola moderna de observabilidad que a un formulario plano.

### Principios visuales

- fondo oscuro suave o gris humo
    
- gradientes discretos en azul/cian
    
- tarjetas con glass effect ligero
    
- jerarquía muy clara
    
- tipografía amplia y limpia
    
- microanimaciones de progreso
    
- sensación de sistema inteligente, no de formulario administrativo
    

### Estructura de pantalla

**Header**

- logo o isotipo simple
    
- título: `DESCARGA MASIVA FACTURAS SRI`
    
- subtítulo: `Carga tu TXT del SRI y ejecuta una corrida auditable de descarga XML`
    

**Bloque 1. Ingreso**

- dropzone para TXT
    
- botón principal: `Analizar archivo`
    
- etiqueta secundaria con nombre del archivo, tamaño y encoding detectado
    

**Bloque 2. Resumen inteligente**  
Tras validar, mostrar tarjetas:

- Filas detectadas
    
- Claves válidas
    
- Claves únicas
    
- Mes detectado
    
- Año detectado
    
- Total a descargar
    

Debajo, un panel de “lectura automática”:

- `Período dominante detectado: febrero 2026`
    
- `Se omitieron X filas inválidas`
    
- `Se detectaron Y claves duplicadas`
    

**Bloque 3. Confirmación elegante**  
En lugar de `confirm()` del navegador, usa modal propio con estilo premium:

`Vas a iniciar la descarga de 36 comprobantes del período febrero 2026.`

Botones:

- `Cancelar`
    
- `Iniciar descarga`
    

**Bloque 4. Ejecución**  
Módulo central con 3 componentes:

1. **barra de progreso**
    
2. **timeline por fases**
    
    - Validación
        
    - Consulta SRI
        
    - Verificación secundaria
        
    - Guardado XML
        
    - Postproceso
        
    - Empaquetado ZIP
        
3. **bitácora viva**  
    con etiquetas por severidad:
    
    - info
        
    - warning
        
    - error
        

**Bloque 5. Diagnóstico del lote**  
Panel muy importante, estilo insight engine:

- `Probable intermitencia del WS`
    
- `Se detectaron respuestas sin XML en claves autorizadas`
    
- `La corrida se ejecutó con 2 workers`
    
- `Se recomienda reintento de 7 comprobantes`
    

**Bloque 6. Resultados**  
Tarjetas KPI:

- XML guardados
    
- Incidencias SRI
    
- Errores técnicos
    
- RIDE generados
    
- XSD válidos
    

Debajo:

- botón `Descargar ZIP XML`
    
- botón `Descargar reporte de incidencias`
    
- botón `Ver detalle de corrida`
    

### Detalle visual recomendado

- colores sobrios: azul profundo, cian, gris grafito, blanco humo
    
- iconografía lineal
    
- sombras suaves
    
- bordes 16–24 px
    
- transiciones rápidas, no decorativas
    
- nada recargado, nada “neón exagerado”
    

### Experiencia de uso

La UI debe dar la impresión de que:

- interpreta el archivo
    
- diagnostica el lote
    
- explica qué está pasando
    
- no solo ejecuta una descarga
    

Ese es el sentido real de una UI AI-first para este caso.

---

### 13. Mensajes finales recomendados

   

**Expandible técnico**

- `14 XML recuperados y almacenados`
    
- `9 respuestas SRI sin datos`
    
- `7 incidencias de transporte o parsing`
    
- `6 RIDE no generados`
    

Así el usuario entiende qué pasó sin entrar al log.

---

### 14. Veredicto ejecutivo

La **v1.1** debe aprobarse como la siguiente versión formal del plan.

Se mantiene lo bueno de tu diseño original:

- foco en TXT del SRI
    
- descarga por WS
    
- persistencia
    
- ZIP y reportes
    
- stack sencillo y controlable
   
