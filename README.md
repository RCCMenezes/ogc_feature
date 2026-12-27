# OGC coordinate locator

Protótipo para receber coordenadas planas ou geográficas, identificar o sistema de referência de coordenadas (CRS, do inglês *Coordinate Reference System*) provável, converter as coordenadas e procurar o lugar correspondente. Também consulta serviços geográficos que seguem os standards do OGC (Open Geospatial Consortium).

![Localização de um ponto em Lisboa](docs/screens/01_localizar.png)

## Interfaces

| Interface | Comando | Endereço |
|---|---|---|
| Localizar coordenadas, converter ficheiros e consultar serviços OGC | `python script.py` | `http://127.0.0.1:8000` |
| Pesquisar serviços geográficos por país | `python script.py servicos` | `http://127.0.0.1:8051` |
| Extrair endereços do OpenStreetMap | `python script.py enderecos` | `http://127.0.0.1:8053` |

## Instalação

É preciso Python 3.11 ou superior. Na pasta do projeto, em PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

## Uso

### Localizar e converter coordenadas

Coordenadas geográficas, longitude e latitude:

```powershell
python script.py localizar --x -9.1393 --y 38.7223 --source-crs EPSG:4326
```

Coordenadas planas sem CRS indicado:

```powershell
python script.py localizar --x -88600 --y -102000
```

Converter para outro CRS:

```powershell
python script.py localizar --x -9.1393 --y 38.7223 --source-crs EPSG:4326 --target-crs EPSG:3763
```

Consultar também uma coleção OGC API Features (substituir o endereço e a coleção pelos do serviço pretendido):

```powershell
python script.py localizar --x -9.1393 --y 38.7223 --source-crs EPSG:4326 --ogc-base https://example.org/ogc --collection lugares
```

### Pesquisar serviços por país

A pesquisa usa o catálogo `data.europa.eu` e testa cada endereço encontrado. A coluna **Teste** mostra:

- **OK**: o serviço respondeu e as camadas podem ser consultadas em «Ver camadas».
- **Ficheiro**: é um ficheiro para descarregar, não um serviço, e não é testado.
- **Erro**: o endereço não respondeu como esperado.

![Pesquisa de serviços em Portugal, ordenada pela coluna Teste](docs/screens/02_servicos.png)

Pela linha de comandos:

```powershell
python scripts\listar_servicos_por_pais.py --country pt --format csv --output servicos_pt.csv
python scripts\listar_servicos_por_pais.py --country de --q "buildings" --q "WFS" --format json --output servicos_de.json
python scripts\listar_servicos_por_pais.py --country all --service-type WFS --format csv --output servicos_wfs_europa.csv
```

### Extrair endereços

Obtém endereços com rua, número de porta, código postal, cidade e geometria, sem duplicados, e grava-os em GeoJSON.

![Extração de endereços em Ulm](docs/screens/03_enderecos.png)

Sem uma lista de códigos postais, só são aceites códigos de 5 algarismos, como os da Alemanha. Na linha de comandos, a opção `--postcodes` permite indicar outros:

```powershell
python scripts\extrair_enderecos_osm.py --help
```

### Comandos instalados

Depois da instalação ficam também disponíveis `ogc-locator`, `ogc-locator-web`, `ogc-list-services`, `ogc-list-services-dash` e `osm-addresses-dash`. A opção `--help` mostra os argumentos de cada um.

## Como funciona

- Se `--source-crs` for indicado, esse CRS é usado como verdade.
- Se não for indicado, não houver contexto e os valores couberem em longitude e latitude, é assumido WGS 84 (`OGC:CRS84`).
- Nos restantes casos, o programa estima candidatos por intervalos típicos, por exemplo:
  - `EPSG:3763` para PT-TM06/ETRS89.
  - `EPSG:3857` para Web Mercator.
  - `EPSG:2154` para Lambert-93.
  - `EPSG:3942` a `EPSG:3950` para as zonas CC de França.
  - `EPSG:25829`, `EPSG:25830`, `EPSG:32629` e `EPSG:32630` para UTM.
- Se for indicado um local em `--context`, o programa procura-o no Nominatim e só aceita os CRS que colocam o ponto dentro dele. Resulta em qualquer país.
- As coordenadas UTM repetem-se em todos os fusos. Se não for possível saber o fuso, o programa pede a cidade ou o CRS, em vez de adivinhar.
- A conversão usa a biblioteca PROJ, através de `pyproj`.
- O lugar é obtido no Nominatim, depois de converter para WGS 84.
- Se for indicado um serviço OGC API Features, o programa chama `/collections/{collection}/items` com `bbox`, `bbox-crs` e `limit`.

Nem sempre é possível identificar o CRS a partir de dois números. As coordenadas planas precisam normalmente de contexto: país, zona UTM, metadados ou CRS declarado. Por isso, a deteção devolve uma confiança e uma lista de candidatos.

### Ficheiros CSV

O programa reconhece o separador (vírgula, ponto e vírgula ou tabulação), a vírgula decimal e a codificação do Excel (Windows-1252), e grava o resultado no mesmo formato. As linhas sem coordenadas válidas ficam no ficheiro com as colunas convertidas vazias, e os números dessas linhas aparecem em `skipped_lines`.

## Standards usados

- [OGC API - Features](https://github.com/opengeospatial/ogcapi-features): consulta de coleções e objetos geográficos, com filtro `bbox`.
- OGC API - Features - Part 2: `bbox-crs` indica o CRS das coordenadas de entrada e `crs` pede a resposta noutro CRS.
- EPSG: códigos dos sistemas de referência.

## Limitações

- É preciso ligação à Internet para os mapas, a procura de lugares e as pesquisas.
- A aplicação não tem autenticação e a página principal pode ler e gravar ficheiros no computador onde corre. Recusa pedidos feitos por outros sites, mas foi feita para uso local e não deve ser exposta na Internet.
- Os serviços com certificado de segurança inválido são recusados.
- Os serviços públicos usados têm limites de utilização, como a [política do Nominatim](https://operations.osmfoundation.org/policies/nominatim/).

## Testes

```powershell
pip install pytest
python -m pytest
```

## Dados e créditos

- Mapas, lugares e endereços: © colaboradores do [OpenStreetMap](https://www.openstreetmap.org/copyright), dados sob a licença ODbL (Open Database License), obtidos através do Nominatim e da Overpass API.
- Catálogo europeu de dados: [data.europa.eu](https://data.europa.eu/).
- Catálogo de geosserviços do Brasil: [INDE](https://inde.gov.br/CatalogoGeoservicos).
- Mapa interativo: [Leaflet](https://leafletjs.com/).

## Licença

Código sob a licença [MIT](LICENSE). Os dados do OpenStreetMap mantêm a licença ODbL.
