# LLM Mock Server

[![GitHub Actions](https://github.com/arthurdanielp/llm-mock-server/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/arthurdanielp/llm-mock-server/actions/workflows/ci.yml)
[![Downloads no Docker Hub](https://img.shields.io/docker/pulls/arthurdanielp/llm-mock-server?logo=docker&label=Docker%20Hub)](https://hub.docker.com/r/arthurdanielp/llm-mock-server)
[![Licença MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Última release](https://img.shields.io/github/v/release/arthurdanielp/llm-mock-server)](https://github.com/arthurdanielp/llm-mock-server/releases/latest)

[English](README.md)

Teste um cliente de chat localmente sem baixar modelos, criar uma conta em um provedor ou pagar por tokens. Você pode repetir uma resposta, recebê-la em partes ou provocar uma falha enquanto outra requisição é atendida normalmente. O servidor não encaminha prompts a provedores de IA.

## Executar com Docker

```sh
docker run --rm -p 127.0.0.1:8000:8000 arthurdanielp/llm-mock-server:0.1.0
```

Em outro terminal, experimente estes comandos em Bash. A resposta do chat será `Hello from LLM Mock Server!`.

```sh
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/v1/models
curl -sS http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}]}'
```

Acesse o [Swagger UI](http://127.0.0.1:8000/docs) ou o [esquema OpenAPI](http://127.0.0.1:8000/openapi.json). O Swagger UI carrega recursos de uma CDN. A API HTTP funciona offline após a instalação.

## Executar a partir do código

```sh
git clone https://github.com/arthurdanielp/llm-mock-server.git
cd llm-mock-server
docker compose up --build --wait
```

Para encerrar, use `docker compose down`. Se preferir executar diretamente com Python 3.12, rode os comandos a seguir na raiz do repositório. No PowerShell, substitua a linha de ativação por `.\.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
python -m uvicorn llm_mock_server.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

## Usar o SDK oficial da OpenAI para Python

Com o servidor em execução, abra outro terminal e ative o mesmo ambiente ou instale o cliente com `python -m pip install "openai>=1.68,<3"`. Aponte o cliente para o endereço local com **/v1** e use uma chave fictícia. Desabilitar as tentativas automáticas garante uma única requisição por chamada.

```python
from openai import OpenAI

with OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="dummy", max_retries=0) as client:
    reply = client.chat.completions.create(
        model="mock-chat",
        messages=[{"role": "user", "content": "Hi"}],
        extra_headers={"X-Mock-Scenario": "success"},
    )
    print(reply.choices[0].message.content)
```

Com a configuração padrão, execute `python examples/client.py` para testar o [exemplo completo](examples/client.py), que também lista modelos, consome o streaming e trata o erro HTTP 429.

## Escolher o cenário por requisição

Envie o cabeçalho `X-Mock-Scenario` na requisição de chat. Ele tem prioridade sobre `LLM_MOCK_DEFAULT_SCENARIO`, que tem prioridade sobre `default_scenario` do JSON. Cada cliente escolhe seu cenário sem alterar o comportamento das demais requisições concorrentes.

| Nome | Comportamento padrão |
| --- | --- |
| `success` | Resposta fixa, HTTP 200 |
| `slow` | Espera 1,5 segundo antes de responder |
| `timeout` | Espera 10 segundos. Configure um limite menor no cliente, como `timeout=0.5`, para provocar a exceção |
| `stream` | Cinco caracteres por bloco e 80 ms entre blocos de conteúdo com `stream: true` |
| `bad_request` | 400, requisição inválida |
| `unauthorized` | 401, falha de autenticação |
| `rate_limit` | 429, limite de requisições atingido |
| `server_error` | 500, erro interno |
| `unavailable` | 503, provedor indisponível |

O campo `stream` no corpo controla o formato da resposta em qualquer cenário de sucesso. Experimente o streaming e a simulação de indisponibilidade.

```sh
curl -N http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'X-Mock-Scenario: stream' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}],"stream":true}'

curl -i http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'X-Mock-Scenario: unavailable' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"Hi"}]}'
```

## Configurar respostas

Use a [configuração padrão](llm_mock_server/default.json) ou o [exemplo reduzido](examples/config.json) como referência. Defina `LLM_MOCK_CONFIG` com o caminho do arquivo JSON. O Compose monta esse arquivo em modo somente leitura. Este exemplo em Bash usa o cenário personalizado `offline` como padrão.

```sh
LLM_MOCK_CONFIG=./examples/config.json LLM_MOCK_DEFAULT_SCENARIO=offline docker compose up --build
```

No PowerShell, defina `$env:LLM_MOCK_CONFIG = "./examples/config.json"` e `$env:LLM_MOCK_DEFAULT_SCENARIO = "offline"` antes de iniciar o Compose ou o Uvicorn. Com `docker run`, monte o arquivo e configure `LLM_MOCK_CONFIG` com o caminho **dentro** do contêiner.

- `models` contém um ou mais IDs únicos. `default_scenario` deve existir em `scenarios`. Os nomes aceitam letras ASCII, números, pontos, sublinhados, barras e hífens.
- Para sucesso, informe um texto em `content`. O campo opcional `chunk_size` indica quantos caracteres enviar por bloco (padrão 8, mínimo 1). Para falhas, informe um `status` da tabela e um texto não vazio em `message`.
- `delay_ms` define a espera antes de qualquer resposta. `chunk_delay_ms` define o intervalo entre blocos de conteúdo no streaming. Ambos usam inteiros não negativos em milissegundos e valem zero por padrão. Uma configuração inválida impede a inicialização. Reinicie o servidor após editar o arquivo.

## Subconjunto da API e limitações

| Rota | Contrato |
| --- | --- |
| `GET /health` | Retorna `{"status":"ok"}` independentemente do cenário de chat |
| `GET /v1/models` | Lista os IDs na ordem configurada. Os padrões são `mock-chat` e `mock-small` |
| `POST /v1/chat/completions` | JSON com `model` e lista não vazia `messages`. Cada mensagem exige `role` (`system`, `user` ou `assistant`) e `content` textual. O booleano opcional `stream` vale false por padrão |

Todos os modelos compartilham os cenários. A resposta tem uma opção do assistente, identificador e horário fixos. Fora do streaming, `usage.simulated` vale true. A contagem fictícia considera palavras separadas por espaços em branco nas mensagens e na resposta. Não serve para faturamento ou limites de tokens. O SSE envia o papel do assistente, blocos de conteúdo, `stop` e `[DONE]`, sem contagem de uso. Falhas retornam JSON com o objeto `error` mesmo quando o cliente pede streaming.

A compatibilidade com a OpenAI é parcial. Modelos e cenários desconhecidos, corpos inválidos e campos extras como `temperature`, `max_tokens`, `tools` e `stream_options` retornam 400. Conteúdo multimodal também retorna 400. Não há Responses API, embeddings, inferência, autenticação real, cotas ou histórico persistente. A aplicação não registra prompts por padrão. Mantenha o acesso em localhost e use dados fictícios.

## Testes e contribuição

Após instalar as dependências de teste, execute `python -m pytest -q`. A suíte inclui requisições concorrentes e integração com o SDK usando um servidor Uvicorn local temporário. A integração contínua também constrói e verifica o contêiner Docker. Consulte os guias de [contribuição](CONTRIBUTING.md) e [segurança](SECURITY.md) e o [histórico de mudanças](CHANGELOG.md).
