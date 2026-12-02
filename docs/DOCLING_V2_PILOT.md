# Granite Docling V2 — candidato e piloto local (01/12/2026)

## Versões e escopo

- Docling Serve CPU 1.41.0 (quay.io/docling-project/docling-serve-cpu:v1.41.0), fixado na branch candidata, inclui docling-slim 2.155.0 e docling-core 2.108.0 conforme release oficial.
- Perfis do piloto: standard (referência), granite_docling_v2_500m (primeiro candidato), granite_docling_v2_2b (recuperação seletiva).
- O V2 é um modelo VLM de extração documental, não uma IA de criação de questões no app. Ele não decide gabaritos ou classificação pedagógica.
- Não misturar motores em um lote retomado: o fluxo OIDC candidato permanece explicitamente standard. Não publicar/reprocessar lotes antigos, nem ativar dispatch, antes de homologar a migração e verificar identidade do motor por lote.
- O piloto não chama Supabase, não grava questões, não usa credenciais OIDC nem dispara Actions. Nenhum serviço pago adicional é necessário para o piloto se houver máquina local compatível. Pesos dos modelos/imagem podem exigir download, RAM e CPU/GPU; não prometer velocidade a partir de benchmarks H100.

## Iniciar localmente, sob demanda

Em máquina própria confiável com Docker, Python >=3.11, espaço e RAM suficientes, e acesso ao registro/modelos. Não executar no servidor de produção. Use os artefatos de pesos oficiais. Verifique o digest da imagem e a versão instalada, conserve a saída no relatório privado; versão declarada no piloto é esperada, não uma atestação do servidor.

```sh
docker pull quay.io/docling-project/docling-serve-cpu:v1.41.0
docker image inspect quay.io/docling-project/docling-serve-cpu:v1.41.0 --format '{{json .RepoDigests}}'
docker run --rm --name eta-docling-v2-pilot \
  -p 127.0.0.1:5001:5001 \
  -e DOCLING_SERVE_ENABLE_UI=false \
  -e DOCLING_SERVE_ENABLE_API_DOCS=false \
  -e DOCLING_SERVE_ENABLE_CALLBACKS=false \
  -e DOCLING_SERVE_ENABLE_REMOTE_SERVICES=false \
  -e DOCLING_SERVE_ALLOW_CUSTOM_VLM_CONFIG=false \
  -e DOCLING_SERVE_ALLOWED_PIPELINES=standard,vlm \
  -e DOCLING_SERVE_ALLOWED_VLM_PRESETS=granite_docling_v2_500m,granite_docling_v2_2b \
  -e DOCLING_SERVE_DEFAULT_VLM_PRESET=granite_docling_v2_500m \
  -e DOCLING_SERVE_DEFAULT_PIPELINE=standard \
  -e DOCLING_SERVE_LOAD_MODELS_AT_BOOT=false \
  -e DOCLING_SERVE_OPTIONS_CACHE_SIZE=1 \
  -e DOCLING_SERVE_IDLE_UNLOAD_SECONDS=120 \
  -e DOCLING_SERVE_MAX_SYNC_WAIT=930 \
  -e DOCLING_SERVE_MAX_SOURCES_PER_REQUEST=1 \
  -e DOCLING_DEVICE=cpu -e DOCLING_NUM_THREADS=2 \
  quay.io/docling-project/docling-serve-cpu:v1.41.0
```

Em outro terminal, confira `curl --fail http://127.0.0.1:5001/health`, instale `pypdf==6.19.0` em um ambiente Python isolado e execute a partir deste repositório:

```sh
python scripts/docling_v2_pilot.py /caminho/privado/material.pdf --pages 3,8,12 --profiles standard,500m --output /caminho/privado/piloto-001
python scripts/docling_v2_pilot.py /caminho/privado/material.pdf --pages 8 --profiles 2b --output /caminho/privado/piloto-002
```

Ao terminar, `docker stop eta-docling-v2-pilot`. Não enviar PDF para serviço de terceiros; o cliente usa exclusivamente endereço IP loopback, sem proxy ou redirecionamentos, e não aceita URLs de origem. O servidor local deve ser confiável e permanecer com callbacks/configurações remotas desabilitados. A disponibilidade de modelos e a utilização efetiva da CPU precisam ser conferidas na máquina. Se o container não disponibilizar pesos, seguir a documentação oficial de artefatos, sem baixar código remoto arbitrário.

## Evidência e critérios para adoção

O piloto separa fisicamente cada página, registra SHA-256 do PDF e de cada página, preset solicitado, tempo, versão esperada do Serve, schema e checksum da resposta, conserva JSON/texto/DocLang retornados sem truncamento. Verifica status success, lista de páginas, geometria e proveniência. Resultados completos continuam AWAITING_EDITORIAL_REVIEW; falhas ou inventário ambíguo ficam RECOVERY. O arquivo report.json nunca libera publicação. Não publicar resultados ou PDFs no GitHub.

Amostra representativa e autorizada: páginas de múltipla escolha, diálogos, tabelas com células mescladas, bancos de palavras, grades de imagens, cenas únicas, texto pequeno, duas colunas, páginas digitalizadas e rotacionadas. Conferir com a página original e registrar por perfil: elementos ausentes/excedentes, texto e alternativas exatos, ordem de leitura, tabelas completas, associação imagem/alvo/gabarito, ausência de resposta indevida, recortes legíveis e latência/RAM. Quantidades de elementos iguais não provam fidelidade. Preservar PyMuPDF para recortar pixels do original; nunca usar reconstrução gerada como ilustração. Para 500M, o modo fine_route é uma opção futura de recuperação com configuração local revisada; não está ativado neste piloto. O modelo 2B é avaliado somente para páginas difíceis, não como fallback automático. A adoção exige comparação comprovada com o pipeline standard, inventário completo, paridade prévia/Word/PDF, integração no contrato existente e validação de persistência/autorizações. Sem inferência automática de licença ou de acerto pedagógico.

## Fontes oficiais

- https://github.com/docling-project/docling-serve/releases/tag/v1.41.0
- https://github.com/docling-project/docling-serve/blob/v1.41.0/docs/usage.md
- https://github.com/docling-project/docling-serve/blob/v1.41.0/docs/configuration.md
- https://docling-project.github.io/docling/usage/model_catalog/
- https://research.ibm.com/blog/new-granite-models-help-agents-put-enterprise-documents-to-work
- https://huggingface.co/ibm-granite/granite-docling-v2-500m
- https://huggingface.co/ibm-granite/granite-docling-v2-2b

Status: implementação candidata, sem execução real do modelo neste ambiente (Docker/Podman, Docling e Transformers indisponíveis). Não houve merge, deploy ou GitHub Actions. Testes sintéticos preparados.

## Homologação parcial — 01/12/2026

### Evidência executada

- Cliente `scripts/docling_v2_pilot.py` recuperado da revisão `d86e5f3b11dcd98c4aab97658fc6a7eb4d763226` e reproduzido localmente com hash Git blob idêntico `c4d0a01c65d9e3fe1b16c66ca48edcfc5c548732`. Não é checkout completo do worker.
- 10/10 testes locais aprovados: presets solicitados e formato de requisição, loopback, geometria, identidade de página, conversão parcial/erro, separação de páginas, fluxo HTTP simulado completo (6 respostas para duas páginas e três perfis, hashes e estado de revisão), recuperação de falhas, recusa de redirecionamento e gravação exclusiva com permissões 0600. O servidor HTTP usado foi um mock com respostas sintéticas, não Docling Serve.
- Conferência em PDF didático fornecido no projeto (392 páginas): oito páginas físicas (1, 10, 11, 30, 100, 196, 390 e 392) separadas pelo cliente e comparadas com a página original via PyMuPDF. Todas preservaram dimensões, rotação, texto extraível e pixels em renderização de escala 1. Nenhum conteúdo ou imagem do livro foi enviado ao repositório ou a serviço externo. Esta verificação não mede OCR, leitura de tabelas ou detecção de figuras.
- Ambiente local: PyMuPDF 1.26.7, pypdf 5.9.0 e PyTorch 2.10.0 CPU, sem CUDA, Docker, Podman, Docling ou Transformers. Consulta ao índice pip não encontrou distribuição Docling no ambiente; sem acesso resolvido aos registros/modelos. Versões locais de bibliotecas auxiliares divergem das fixadas no worker, portanto não substituem validação no container oficial.
- Revisão da API documentada para Serve v1.41.0 confirmou os campos `file_sources` e `http_sources` e os presets V2 no catálogo oficial; envelope HTTP do worker atualizado no commit `166595279b8714328c1986c30812f45aab934768`. Não testado contra servidor real.

### Decisão de release

`CLIENT_MOCK_PASS / SOURCE_PAGE_SPLIT_PASS / MODEL_INFERENCE_NOT_RUN / NOT_RELEASED`.

Restam execução do container oficial, identificação de versão/digest, carregamento dos pesos e comparação standard x 500M x 2B em corpus autorizado, com métricas de fidelidade por exercício e custo/tempo. Não inferir aprovação dos modelos a partir do mock. Verificar retomada de lote sem misturar versões e contrato de persistência do app. Não habilitar importação em massa nem alterar produção antes do gate final. Nenhum GitHub Actions disparado; nenhum serviço contratado.
