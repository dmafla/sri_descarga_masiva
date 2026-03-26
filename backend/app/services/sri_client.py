import random
import time
import xml.etree.ElementTree as ET

import httpx

from backend.app.config import settings


SOAP_ENV_NS = {"soap": "http://schemas.xmlsoap.org/soap/envelope/"}
AUTH_NS = "http://ec.gob.sri.ws.autorizacion"
CONSULTA_NS = "http://ec.gob.sri.ws.consultas"
CONTRACT_FAULT_MARKERS = (
    "Message part",
    "was not recognized",
    "Cannot find dispatch method",
)


class SriClient:
    def __init__(self) -> None:
        self.timeout = settings.request_timeout

    def authorization_request(self, clave_acceso: str) -> dict:
        body = self._build_authorization_body(clave_acceso)
        return self._post_soap(
            settings.authorization_url,
            body,
            "authorization",
            self._parse_authorization_response,
        )

    def consulta_request(self, clave_acceso: str) -> dict:
        body = self._build_consulta_body(clave_acceso)
        return self._post_soap(
            settings.consulta_url,
            body,
            "consulta",
            self._parse_consulta_response,
        )

    def _build_authorization_body(self, clave_acceso: str) -> str:
        return f"""
        <soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ec="{AUTH_NS}">
          <soapenv:Header/>
          <soapenv:Body>
            <ec:autorizacionComprobante>
              <claveAccesoComprobante>{clave_acceso}</claveAccesoComprobante>
            </ec:autorizacionComprobante>
          </soapenv:Body>
        </soapenv:Envelope>
        """.strip()

    def _build_consulta_body(self, clave_acceso: str) -> str:
        return f"""
        <soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:con="{CONSULTA_NS}">
          <soapenv:Header/>
          <soapenv:Body>
            <con:consultarEstadoAutorizacionComprobante>
              <claveAcceso>{clave_acceso}</claveAcceso>
            </con:consultarEstadoAutorizacionComprobante>
          </soapenv:Body>
        </soapenv:Envelope>
        """.strip()

    def _post_soap(self, url: str, body: str, ws_name: str, parser) -> dict:
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout, verify=True) as client:
                response = client.post(
                    url,
                    headers={"Content-Type": "text/xml; charset=utf-8"},
                    content=body.encode("utf-8"),
                )
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return {
                "ok": response.is_success,
                "http_status": response.status_code,
                "elapsed_ms": elapsed_ms,
                "raw_text": response.text,
                "raw_request": body,
                "ws_name": ws_name,
                "parsed": parser(response.text),
            }
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return {
                "ok": False,
                "http_status": None,
                "elapsed_ms": elapsed_ms,
                "raw_text": "",
                "raw_request": body,
                "ws_name": ws_name,
                "error": str(exc),
                "parsed": {
                    "soap_status": "TRANSPORT_ERROR",
                    "classification": "transport_error",
                    "messages": [str(exc)],
                },
            }
        finally:
            time.sleep(settings.inter_request_delay + random.uniform(0, 0.25))

    def _parse_authorization_response(self, xml_text: str) -> dict:
        root = self._parse_xml(xml_text)
        if isinstance(root, dict):
            return root

        fault = self._extract_fault(root)
        if fault:
            return fault

        numero = self._find_text(root, "numeroComprobantes")
        if numero == "0":
            return {
                "soap_status": "OK",
                "classification": "sin_datos",
                "messages": ["AutorizacionComprobantesOffline sin comprobantes para la clave consultada"],
            }

        auth = self._find_first(root, "autorizacion")
        if auth is None:
            return {
                "soap_status": "NO_DATA",
                "classification": "sin_datos",
                "messages": ["Respuesta sin nodo de autorizacion"],
            }

        return self._parse_authorization_node(auth)

    def _parse_consulta_response(self, xml_text: str) -> dict:
        root = self._parse_xml(xml_text)
        if isinstance(root, dict):
            return root

        fault = self._extract_fault(root)
        if fault:
            return fault

        estado = self._find_text(root, "estado")
        identificador = self._find_text(root, "identificador")
        mensaje = self._find_text(root, "mensaje")
        informacion_adicional = self._find_text(root, "informacionAdicional")
        tipo = self._find_text(root, "tipo")
        comprobante = self._find_text(root, "comprobante")
        messages = [value for value in [mensaje, informacion_adicional] if value]

        classification = "sin_datos"
        normalized_estado = (estado or "").upper()
        normalized_message = " ".join(messages).lower()

        if "fuera del rango permitido" in normalized_message:
            classification = "fuera_rango"
        elif normalized_estado == "AUTORIZADO":
            classification = "authorized" if comprobante else "authorized_no_xml"
        elif normalized_estado in {"NO AUTORIZADO", "RECHAZADA"}:
            if "anulad" in normalized_message:
                classification = "anulado"
            elif identificador == "99" or "no existe" in normalized_message or "no se encontro" in normalized_message:
                classification = "sin_datos"
            else:
                classification = "no_autorizado"
        elif normalized_estado == "PENDIENTE":
            classification = "pendiente"
        elif normalized_estado == "ANULADO":
            classification = "anulado"

        return {
            "soap_status": "OK",
            "estado": estado,
            "sri_identifier": identificador,
            "sri_message_type": tipo,
            "sri_additional_info": informacion_adicional,
            "comprobante": comprobante,
            "classification": classification,
            "messages": messages,
        }

    def _parse_authorization_node(self, auth: ET.Element) -> dict:
        estado = self._find_text(auth, "estado")
        comprobante = self._find_text(auth, "comprobante")
        numero = self._find_text(auth, "numeroAutorizacion")
        mensajes = [msg.text.strip() for msg in auth.iter() if self._strip_ns(msg.tag) == "mensaje" and msg.text]

        classification = "sin_datos"
        if estado == "AUTORIZADO":
            classification = "authorized" if comprobante else "authorized_no_xml"
        elif estado == "NO AUTORIZADO":
            classification = "no_autorizado"
        elif estado == "PENDIENTE":
            classification = "pendiente"
        elif estado == "ANULADO":
            classification = "anulado"

        return {
            "soap_status": "OK",
            "estado": estado,
            "numero_autorizacion": numero,
            "comprobante": comprobante,
            "classification": classification,
            "messages": mensajes,
        }

    def _parse_xml(self, xml_text: str) -> ET.Element | dict:
        try:
            return ET.fromstring(xml_text)
        except ET.ParseError as exc:
            return {
                "soap_status": "PARSING_ERROR",
                "classification": "parsing_error",
                "messages": [str(exc)],
            }

    def _extract_fault(self, root: ET.Element) -> dict | None:
        fault = root.find(".//soap:Fault", SOAP_ENV_NS)
        if fault is None:
            return None

        fault_code = fault.findtext("faultcode")
        fault_string = fault.findtext("faultstring") or "SOAP Fault"
        classification = "soap_fault_contract" if any(marker in fault_string for marker in CONTRACT_FAULT_MARKERS) else "business_error"
        return {
            "soap_status": "FAULT",
            "soap_fault_code": fault_code,
            "soap_fault_string": fault_string,
            "classification": classification,
            "messages": [fault_string],
        }

    @staticmethod
    def _find_first(root: ET.Element, local_name: str) -> ET.Element | None:
        for elem in root.iter():
            if SriClient._strip_ns(elem.tag) == local_name:
                return elem
        return None

    @staticmethod
    def _find_text(root: ET.Element, local_name: str) -> str | None:
        for elem in root.iter():
            if SriClient._strip_ns(elem.tag) == local_name:
                return (elem.text or "").strip() or None
        return None

    @staticmethod
    def _strip_ns(value: str) -> str:
        return value.split("}", 1)[-1]


sri_client = SriClient()



