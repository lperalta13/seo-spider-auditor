# SEO Spider Pro

SEO Spider Pro e uma ferramenta de auditoria SEO tecnica em Python. Esta etapa
cria apenas a estrutura inicial do projeto, a CLI com Typer e a base Docker para
executar o projeto sem depender do Python instalado no Windows.

## Requisitos

- Docker Desktop
- Docker Compose v2

## Rodando com Docker

Construa a imagem:

```powershell
docker compose build
```

Veja a ajuda da CLI:

```powershell
docker compose run --rm seo-spider python main.py --help
```

## Comandos CLI

Iniciar um crawl placeholder:

```powershell
docker compose run --rm seo-spider python main.py crawl https://teatrinetv.com.br --max-urls 100 --depth 2
```

Consultar status placeholder:

```powershell
docker compose run --rm seo-spider python main.py status 1
```

Gerar relatorio placeholder:

```powershell
docker compose run --rm seo-spider python main.py report 1
```

Ver a versao:

```powershell
docker compose run --rm seo-spider python main.py version
```

## Estrutura

- `app/crawler/`: reservado para a Fase 1 do crawler assincrono.
- `app/parser/`: reservado para extração de dados SEO do HTML.
- `app/analyzer/`: reservado para regras e detecção de problemas.
- `app/storage/`: reservado para persistencia futura.
- `app/reports/`: reservado para exportação de relatorios.
- `app/cli/`: comandos da interface de linha de comando.
- `data/`: banco local e arquivos temporarios.
- `exports/`: relatorios gerados.
- `tests/`: testes unitarios, integracao e fixtures.

## Estado Atual

O crawler ainda nao foi implementado. Os comandos retornam mensagens
placeholder para validar a CLI e o ambiente Docker.
