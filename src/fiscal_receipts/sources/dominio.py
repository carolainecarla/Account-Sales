"""Cliente da API de integração do Domínio (Thomson Reuters / Onvio).

Autenticação em duas camadas (documentação "Integração API para ERPs" do Domínio):
1. OAuth2 client credentials em ``auth.thomsonreuters.com`` (client_id/client_secret
   fornecidos pela Thomson Reuters, ``audience`` da API) → Bearer token.
2. ``x-integration-key`` por empresa: o escritório gera a "chave do cliente" no
   Onvio Gestão (menu API); ``enable_activation`` troca essa chave pela chave de
   integração definitiva, que guardamos cifrada no cofre.

Importante: a API pública do Domínio é voltada ao envio de documentos (ex.: XML de
notas) e à ativação da integração; ela não expõe um "status de transmissão do SPED".
No automatizador ela é usada para *validar o vínculo* de cada empresa da carteira;
o cadastro de empresas/obrigações vem do próprio sistema (CSV exportado do Domínio
ou cadastro manual). Rotas configuráveis — confira com o portal do desenvolvedor.
"""

from __future__ import annotations

import base64
import threading
import time
from typing import Any

import httpx


class DominioError(RuntimeError):
    pass


class DominioClient:
    ACTIVATION_ENABLE = "/integration/v1/activation/enable"
    ACTIVATION_INFO = "/integration/v1/activation/info"

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        token_url: str,
        audience: str,
        api_base: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._token_url = token_url
        self._audience = audience
        self._http = httpx.Client(base_url=api_base.rstrip("/"), timeout=30, transport=transport)
        self._auth_http = httpx.Client(timeout=30, transport=transport)
        self._token: str | None = None
        self._token_exp = 0.0
        self._lock = threading.Lock()

    def _access_token(self) -> str:
        with self._lock:
            if self._token and time.monotonic() < self._token_exp:
                return self._token
            basic = base64.b64encode(f"{self._client_id}:{self._client_secret}".encode()).decode()
            r = self._auth_http.post(
                self._token_url,
                headers={"Authorization": f"Basic {basic}"},
                data={"grant_type": "client_credentials", "client_id": self._client_id, "audience": self._audience},
            )
            if r.status_code != 200:
                raise DominioError(f"falha ao obter token do Domínio ({r.status_code})")
            data = r.json()
            self._token = data["access_token"]
            self._token_exp = time.monotonic() + max(int(data.get("expires_in", 3600)) - 60, 30)
            return self._token

    def _request(self, method: str, path: str, integration_key: str, **kw: Any) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._access_token()}", "x-integration-key": integration_key}
        r = self._http.request(method, path, headers=headers, **kw)
        if r.status_code == 401:
            with self._lock:
                self._token = None  # token expirado/revogado: renova uma vez
            headers["Authorization"] = f"Bearer {self._access_token()}"
            r = self._http.request(method, path, headers=headers, **kw)
        return r

    def enable_activation(self, client_key: str) -> str:
        """Troca a chave do cliente (gerada no Onvio) pela chave de integração."""
        r = self._request("POST", self.ACTIVATION_ENABLE, client_key)
        if r.status_code >= 300:
            raise DominioError(f"ativação recusada ({r.status_code}): {r.text[:200]}")
        key = r.json().get("integrationKey")
        if not key:
            raise DominioError("resposta de ativação sem integrationKey")
        return str(key)

    def activation_info(self, integration_key: str) -> dict[str, Any]:
        r = self._request("GET", self.ACTIVATION_INFO, integration_key)
        if r.status_code >= 300:
            raise DominioError(f"consulta de ativação falhou ({r.status_code})")
        return r.json()
