import json
from coletorGenerico import ColetorBase


class ColetorGBIF(ColetorBase):
    """
    Coletor unificado para as 5 categorias do portal GBIF (https://www.gbif.org/):
    - Occurrences (/v1/occurrence/search)
    - Taxa (/v1/species/search)
    - Datasets (/v1/dataset/search)
    - Publishers (/v1/organization)
    - Resources and articles (/v1/literature/search)
    """
    CATEGORIAS_DISPONIVEIS = ("occurrences", "taxa", "datasets", "publishers", "articles")

    def __init__(self, categorias: tuple = None, dir_base: str = "OBIS_Coletas"):
        super().__init__(nome_fonte="GBIF", dir_base=dir_base)
        self.api_url = "https://api.gbif.org/v1"
        self.web_url = "https://www.gbif.org"
        self.categorias = categorias if categorias else self.CATEGORIAS_DISPONIVEIS

    def _buscar_occurrences(self, termo: str, limite: int) -> list:
        resp = self.session.get(
            f"{self.api_url}/occurrence/search",
            params={"q": termo, "limit": limite},
            timeout=30
        )
        resp.raise_for_status()
        itens = []
        for r in resp.json().get("results", []):
            key = str(r.get("key", ""))
            especie = r.get("species") or r.get("scientificName") or "Ocorrência sem táxon identificado"
            local = r.get("locality") or r.get("stateProvince") or r.get("country") or "Localidade não informada"
            lat, lon = r.get("decimalLatitude"), r.get("decimalLongitude")
            coords = f" ({lat}, {lon})" if lat is not None and lon is not None else ""

            links = [
                {
                    "url": f"{self.web_url}/occurrence/{key}",
                    "esquema": "WWW:LINK-1.0-http--link",
                    "descricao": "[Occurrences] Página do registro no GBIF"
                },
                {
                    "url": f"{self.api_url}/occurrence/{key}",
                    "esquema": "WWW:LINK-1.0-http--json",
                    "descricao": "[Occurrences] Metadados Darwin Core (JSON)"
                }
            ]

            # Se o registro possuir imagens/mídia associada, adiciona para download na pasta Imagens
            for media in r.get("media", []):
                img_url = media.get("identifier")
                if img_url and media.get("type") == "StillImage":
                    links.append({
                        "url": img_url,
                        "esquema": "IMAGE/JPEG",
                        "descricao": f"[Occurrences] Mídia associada ({media.get('format', 'imagem')})"
                    })

            itens.append({
                "id": f"occ_{key}",
                "fonte": self.nome_fonte,
                "titulo": f"[Occurrence] {especie} - {local}",
                "resumo": f"Base: {r.get('basisOfRecord', 'N/A')} | Dataset: {r.get('datasetName', 'N/A')} | Coords:{coords}",
                "data": str(r.get("eventDate", "")),
                "links_acesso": links
            })
        return itens

    def _buscar_taxa(self, termo: str, limite: int) -> list:
        resp = self.session.get(
            f"{self.api_url}/species/search",
            params={"q": termo, "limit": limite},
            timeout=30
        )
        resp.raise_for_status()
        itens = []
        for r in resp.json().get("results", []):
            key = str(r.get("key", ""))
            nome_cientifico = r.get("scientificName") or r.get("canonicalName") or f"Taxon_{key}"
            rank = r.get("rank", "")
            status = r.get("taxonomicStatus", "")
            classificacao = " > ".join(
                filter(None, [r.get("kingdom"), r.get("phylum"), r.get("class"), r.get("order"), r.get("family")])
            )

            itens.append({
                "id": f"taxon_{key}",
                "fonte": self.nome_fonte,
                "titulo": f"[Taxon] {nome_cientifico} ({rank})",
                "resumo": f"Status: {status} | Taxonomia: {classificacao}",
                "data": "",
                "links_acesso": [
                    {
                        "url": f"{self.web_url}/species/{key}",
                        "esquema": "WWW:LINK-1.0-http--link",
                        "descricao": "[Taxa] Ficha taxonômica no GBIF"
                    },
                    {
                        "url": f"{self.api_url}/species/{key}",
                        "esquema": "WWW:LINK-1.0-http--json",
                        "descricao": "[Taxa] Detalhes taxonômicos via API JSON"
                    }
                ]
            })
        return itens

    def _buscar_datasets(self, termo: str, limite: int) -> list:
        resp = self.session.get(
            f"{self.api_url}/dataset/search",
            params={"q": termo, "limit": limite},
            timeout=30
        )
        resp.raise_for_status()
        itens = []
        for r in resp.json().get("results", []):
            key = str(r.get("key", ""))
            titulo = r.get("title") or f"Dataset_{key}"
            resumo = r.get("description") or f"Tipo: {r.get('type', 'N/A')} | Publicador: {r.get('publishingOrganizationTitle', 'N/A')}"

            links = [
                {
                    "url": f"{self.web_url}/dataset/{key}",
                    "esquema": "WWW:LINK-1.0-http--link",
                    "descricao": "[Datasets] Página do conjunto de dados no GBIF"
                },
                {
                    "url": f"{self.api_url}/dataset/{key}/document",
                    "esquema": "WWW:DOWNLOAD-1.0-http--download-EML",
                    "descricao": "[Datasets] Metadados EML (XML)"
                }
            ]

            # Verifica endpoints reais do dataset para download direto do pacote DwC-A (.zip)
            try:
                det = self.session.get(f"{self.api_url}/dataset/{key}", timeout=15).json()
                for ep in det.get("endpoints", []):
                    if ep.get("type") == "DWC_ARCHIVE" and ep.get("url"):
                        links.append({
                            "url": ep["url"],
                            "esquema": "WWW:DOWNLOAD-1.0-http--download-ZIP",
                            "descricao": "[Datasets] Download direto Darwin Core Archive (DwC-A ZIP)"
                        })
            except Exception:
                pass

            itens.append({
                "id": f"ds_{key}",
                "fonte": self.nome_fonte,
                "titulo": f"[Dataset] {titulo}",
                "resumo": resumo,
                "data": str(r.get("pubDate") or r.get("modified") or ""),
                "links_acesso": links
            })
        return itens

    def _buscar_publishers(self, termo: str, limite: int) -> list:
        resp = self.session.get(
            f"{self.api_url}/organization",
            params={"q": termo, "limit": limite},
            timeout=30
        )
        resp.raise_for_status()
        itens = []
        for r in resp.json().get("results", []):
            key = str(r.get("key", ""))
            titulo = r.get("title") or f"Publisher_{key}"
            cidade_pais = ", ".join(filter(None, [r.get("city"), r.get("country")]))
            resumo = r.get("description") or f"Instituição publicadora ({cidade_pais}) | Datasets publicados: {r.get('numPublishedDatasets', 0)}"

            links = [
                {
                    "url": f"{self.web_url}/publisher/{key}",
                    "esquema": "WWW:LINK-1.0-http--link",
                    "descricao": "[Publishers] Página da instituição no GBIF"
                }
            ]
            for hp in r.get("homepage", []):
                if hp.startswith("http"):
                    links.append({
                        "url": hp,
                        "esquema": "WWW:LINK-1.0-http--link",
                        "descricao": "[Publishers] Site institucional oficial"
                    })

            itens.append({
                "id": f"pub_{key}",
                "fonte": self.nome_fonte,
                "titulo": f"[Publisher] {titulo}",
                "resumo": resumo,
                "data": str(r.get("created", "")),
                "links_acesso": links
            })
        return itens

    def _buscar_articles(self, termo: str, limite: int) -> list:
        resp = self.session.get(
            f"{self.api_url}/literature/search",
            params={"q": termo, "limit": limite},
            timeout=30
        )
        resp.raise_for_status()
        itens = []
        for r in resp.json().get("results", []):
            lid = str(r.get("id", ""))
            titulo = r.get("title") or f"Artigo_{lid}"
            autores = ", ".join(
                f"{a.get('lastName', '')}, {a.get('firstName', '')}".strip(", ")
                for a in r.get("authors", [])[:4]
            )
            revista = r.get("source", "")
            ano = str(r.get("year", ""))
            doi = r.get("identifiers", {}).get("doi", "")
            resumo = r.get("abstract") or f"Autores: {autores} | Periódico: {revista} ({ano})"

            links = [
                {
                    "url": f"{self.web_url}/literature/{lid}",
                    "esquema": "WWW:LINK-1.0-http--link",
                    "descricao": "[Resources/Articles] Registro bibliográfico no GBIF"
                }
            ]
            if doi:
                links.append({
                    "url": f"https://doi.org/{doi}",
                    "esquema": "WWW:LINK-1.0-http--doi",
                    "descricao": f"[Resources/Articles] DOI ({doi})"
                })
            for web in r.get("websites", []):
                if web.startswith("http"):
                    esquema = "WWW:DOWNLOAD-1.0-http--download-PDF" if web.lower().endswith(".pdf") else "WWW:LINK-1.0-http--link"
                    links.append({
                        "url": web,
                        "esquema": esquema,
                        "descricao": "[Resources/Articles] Acesso externo / texto completo"
                    })

            itens.append({
                "id": f"art_{lid}",
                "fonte": self.nome_fonte,
                "titulo": f"[Article] {titulo}",
                "resumo": resumo,
                "data": ano,
                "links_acesso": links
            })
        return itens

    def buscar_metadados(self, termo: str, limite: int = 100) -> list:
        """
        Distribui o limite entre as categorias selecionadas e consolida
        todos os registros no padrão esperado pela ColetorBase.
        """
        mapeamento = {
            "occurrences": self._buscar_occurrences,
            "taxa": self._buscar_taxa,
            "datasets": self._buscar_datasets,
            "publishers": self._buscar_publishers,
            "articles": self._buscar_articles,
        }

        cats_validas = [c for c in self.categorias if c in mapeamento]
        if not cats_validas:
            return []

        limite_por_cat = max(1, limite // len(cats_validas))
        todos_resultados = []

        for cat in cats_validas:
            try:
                print(f"  -> Consultando GBIF [{cat.upper()}] (até {limite_por_cat} itens)...")
                itens = mapeamento[cat](termo, limite_por_cat)
                todos_resultados.extend(itens)
            except Exception as e:
                print(f"  [ERRO] Falha ao consultar GBIF [{cat}]: {e}")

        return todos_resultados


if __name__ == "__main__":
    # 1. Busca em todas as 5 seções do portal (Occurrences, Taxa, Datasets, Publishers, Articles)
    coletor_geral = ColetorGBIF()
    coletor_geral.executar(termo="Rio Doce", limite=100, baixar_arquivos=True)

    # 2. Exemplo filtrando apenas Datasets e Artigos Científicos
    # coletor_especifico = ColetorGBIF(categorias=("datasets", "articles"))
    # coletor_especifico.executar(termo="Mariana", limite=40, baixar_arquivos=True)