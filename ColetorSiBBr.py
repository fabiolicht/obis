from coletorGenerico import ColetorBase


class ColetorSiBBrListas(ColetorBase):
    """
    Coletor para o portal de Listas de Espécies do SiBBr:
    https://specieslist.sibbr.gov.br/public/speciesLists
    """
    def __init__(self, dir_base: str = "OBIS_Coletas"):
        super().__init__(nome_fonte="SiBBr_ListasEspecies", dir_base=dir_base)
        self.base_url = "https://specieslist.sibbr.gov.br"

    def buscar_metadados(self, termo: str, limite: int = 100) -> list:
        endpoint = f"{self.base_url}/ws/speciesList"
        params = {
            "q": termo,
            "max": limite,
            "offset": 0,
            "sort": "dateCreated",
            "order": "desc"
        }

        resultados = []
        try:
            resp = self.session.get(endpoint, params=params, verify=False, timeout=30)
            resp.raise_for_status()
            dados = resp.json()

            listas = dados.get("lists", dados if isinstance(dados, list) else [])

            for item in listas[:limite]:
                dr_uid = item.get("dataResourceUid", "")
                titulo = item.get("listName") or f"Lista_{dr_uid}"
                descricao = item.get("description") or "Sem descrição disponível."
                data_criacao = item.get("dateCreated", "")

                url_pagina = f"{self.base_url}/speciesListItem/list/{dr_uid}"
                url_csv = f"{self.base_url}/speciesList/wireless/csv/{dr_uid}"
                url_json = f"{self.base_url}/ws/speciesListItems/{dr_uid}?includeKVP=true"

                resultados.append({
                    "id": dr_uid,
                    "fonte": self.nome_fonte,
                    "titulo": titulo,
                    "resumo": descricao,
                    "data": data_criacao,
                    "links_acesso": [
                        {
                            "url": url_pagina,
                            "esquema": "WWW:LINK-1.0-http--link",
                            "descricao": "Página da lista no portal SiBBr"
                        },
                        {
                            "url": url_csv,
                            "esquema": "WWW:DOWNLOAD-1.0-http--download-CSV",
                            "descricao": "Download direto da lista de espécies (CSV)"
                        },
                        {
                            "url": url_json,
                            "esquema": "WWW:LINK-1.0-http--json",
                            "descricao": "Itens e atributos (KVP) via API JSON"
                        }
                    ]
                })
        except Exception as e:
            print(f"[{self.nome_fonte}] Erro na consulta à API: {e}")

        return resultados


class ColetorSiBBrOcorrencias(ColetorBase):
    """
    Coletor para o Portal de Dados / Biocache do SiBBr (https://sibbr.gov.br/):
    Consulta coleções/conjuntos de dados (Collectory) e ocorrências georreferenciadas (Biocache).
    """
    def __init__(self, dir_base: str = "OBIS_Coletas"):
        super().__init__(nome_fonte="SiBBr_PortalDados", dir_base=dir_base)
        self.collectory_url = "https://collections.sibbr.gov.br/collectory/ws"
        self.biocache_url = "https://biocache-ws.sibbr.gov.br/ws"

    def buscar_metadados(self, termo: str, limite: int = 100) -> list:
        resultados = []
        termo_lower = termo.lower()

        # 1. Busca em Recursos de Dados / Datasets catalogados no Collectory
        try:
            resp_dr = self.session.get(f"{self.collectory_url}/dataResource", verify=False, timeout=30)
            if resp_dr.status_code == 200:
                recursos = resp_dr.json()
                for rec in recursos:
                    nome = rec.get("name", "")
                    if termo_lower in nome.lower():
                        uid = rec.get("uid", "")
                        # Busca detalhes completos do recurso
                        det_resp = self.session.get(f"{self.collectory_url}/dataResource/{uid}", verify=False, timeout=20)
                        det = det_resp.json() if det_resp.status_code == 200 else {}

                        url_csv_ocorrencias = (
                            f"{self.biocache_url}/occurrences/index/download"
                            f"?q=data_resource_uid:{uid}&reasonTypeId=10&file={uid}.csv"
                        )

                        resultados.append({
                            "id": uid,
                            "fonte": self.nome_fonte,
                            "titulo": nome,
                            "resumo": det.get("pubDescription") or det.get("techDescription") or "Conjunto de dados SiBBr",
                            "data": det.get("lastUpdated", ""),
                            "links_acesso": [
                                {
                                    "url": f"https://collections.sibbr.gov.br/collectory/public/show/{uid}",
                                    "esquema": "WWW:LINK-1.0-http--link",
                                    "descricao": "Metadados do conjunto de dados no Collectory"
                                },
                                {
                                    "url": url_csv_ocorrencias,
                                    "esquema": "WWW:DOWNLOAD-1.0-http--download-CSV",
                                    "descricao": "Exportação CSV de ocorrências deste recurso"
                                }
                            ]
                        })
                        if len(resultados) >= limite:
                            return resultados
        except Exception as e:
            print(f"[{self.nome_fonte}] Aviso ao consultar Collectory: {e}")

        # 2. Busca por termo textual/espacial no Biocache (agrupado por conjunto de dados)
        restante = limite - len(resultados)
        if restante > 0:
            try:
                params = {
                    "q": f'"{termo}"',
                    "pageSize": 0,
                    "facets": "data_resource_uid",
                    "flimit": restante
                }
                resp_bio = self.session.get(f"{self.biocache_url}/occurrences/search", params=params, verify=False, timeout=30)
                resp_bio.raise_for_status()
                dados_bio = resp_bio.json()

                facets = dados_bio.get("facetResults", [])
                ids_existentes = {r["id"] for r in resultados}

                for facet in facets:
                    if facet.get("fieldName") == "data_resource_uid":
                        for item in facet.get("fieldResult", []):
                            label = item.get("label", "Recurso SiBBr")
                            qtd = item.get("count", 0)
                            fq = item.get("fq", "")
                            uid = fq.split(":")[-1].strip('"') if ":" in fq else label

                            if uid in ids_existentes:
                                continue

                            url_busca = f"https://biocache.sibbr.gov.br/occurrences/search?q={termo}&fq={fq}"
                            url_download = (
                                f"{self.biocache_url}/occurrences/index/download"
                                f"?q={termo}&fq={fq}&reasonTypeId=10&file={uid}_{self.limpar_nome(termo)}.csv"
                            )

                            resultados.append({
                                "id": uid,
                                "fonte": self.nome_fonte,
                                "titulo": f"{label} ({qtd} registros)",
                                "resumo": f"Conjunto de dados com {qtd} ocorrências associadas ao termo '{termo}'.",
                                "data": "",
                                "links_acesso": [
                                    {
                                        "url": url_busca,
                                        "esquema": "WWW:LINK-1.0-http--link",
                                        "descricao": "Visualizar ocorrências filtradas no Biocache"
                                    },
                                    {
                                        "url": url_download,
                                        "esquema": "WWW:DOWNLOAD-1.0-http--download-CSV",
                                        "descricao": "Baixar planilha CSV das ocorrências filtradas"
                                    }
                                ]
                            })
            except Exception as e:
                print(f"[{self.nome_fonte}] Erro na consulta ao Biocache: {e}")

        return resultados[:limite]


if __name__ == "__main__":
    termos_busca = ["Rio Doce", "Mariana"]

    coletor_listas = ColetorSiBBrListas()
    coletor_dados = ColetorSiBBrOcorrencias()

    for termo in termos_busca:
        coletor_listas.executar(termo=termo, limite=50, baixar_arquivos=True)
        coletor_dados.executar(termo=termo, limite=50, baixar_arquivos=True)