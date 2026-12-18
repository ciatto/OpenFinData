# OpenFinData MCP na Ciatto Kubernetes

Este material **só prepara** a admissão; não publica, não faz deploy e não altera o Sigma.
Use o operador CIATTO do [fluxo #961](https://github.com/ciatto/ciatto-ops/pull/961),
sem Coolify, Cloudflare, GitHub Actions ou escrita direta por kubectl.

## Preparação offline

1. Obtenha os JSONs **originais e autenticados**: recibo de publicação do Builder
   para `ciatto-openfindata` e evidências do Registry do mesmo digest
   (`remote_manifest` com menos de 30 dias e `cross_host_pull` em outro host com
   menos de 7 dias). Build sem publicação não serve. Não use fixtures, tags
   móveis, digest calculado localmente nem substitua os recibos por capturas.
2. No checkout local, rode:

   ```sh
   go run ./deploy/ciatto-kubernetes/render.go -receipt "$RECEIPT_JSON" -evidence "$REGISTRY_EVIDENCE_JSON" > "$BUNDLE_JSON"
   go test ./deploy/ciatto-kubernetes/render.go ./deploy/ciatto-kubernetes/render_test.go
   ```

   Não versione o JSON gerado. O gerador confere escopo, correspondência e validade
   dos campos e gera os SHA-256 em JSON canônico do Go, mas **não autentica** os
   arquivos. A autoridade continua sendo a validação online do operador.
   A anotação `migration-state=admitted` é o formato da proposta, não um recibo.
3. Operador responsável: revise o namespace dedicado
   `ciatto-openfindata-production` em `ciatto-production`, com grants
   exatos de namespace e projeto `ciatto-openfindata` e provider `ciatto_ops`.
   Matricule somente o `stateless_admission_binding` gerado na política do tenant.
   Revise a capacidade de pull já aprovada da plataforma; não acrescente tokens
   ao manifesto. O pod não recebe token ambiente de ServiceAccount. O
   `nodeSelector` fixa o workload no VPS 30 FRONT, hostname Kubernetes
   `ciatto-k8s-front-ends-server`. Confirme o nó Ready e esse rótulo antes de
   ativar; não remova o seletor para contornar falha de agendamento. A versão
   anterior sem seletor não garante execução fora da infraestrutura legada.

## Operador, separado do acesso público

- Em `POST /api/v1/operations/plan`, proponha `action=create`,
  `target_kind=deployments`, `target_id=ciatto-openfindata`,
  `cluster_id=ciatto-production` e o namespace dedicado. O `payload` contém
  `manifest` (campo `deployment` do bundle) e `release`. Passe pelas etapas
  `approve`, `reauthenticate` e `execute` da operação. Aguarde recibo
  `succeeded` e confirme Deployment ainda em zero réplicas.
- Planeje o `create` de `services` no mesmo destino, usando `service` como
  `manifest`, o mesmo `release` e o `stateless_admission_id` do Deployment.
  Execute os mesmos gates. Confirme ClusterIP privada e somente TCP 8000.
- Rode `activation-preflight` e o plano governado de ativação; confira
  `rollout` e `release-cycle`, probes `/health` e disponibilidade interna.
  Exercite o MCP internamente com dados públicos (initialize, tools/list e
  IPCA com mês, valor e link oficial). Guarde o recibo de cada etapa.

## Ingresso e teste do Sigma

O bundle não inclui Namespace nem HTTPRoute. A equipe responsável pelo
gateway deve aprovar o namespace dedicado na lista de namespaces observados,
no RBAC de leitura e no rótulo `gateway.ciatto.app/edge=allowed`. Depois de
comprovar saúde interna, use um HTTPRoute no mesmo namespace, com um hostname
CIATTO exato já admitido, `parentRefs` para `ciatto-gateway/ciatto-edge` e
`sectionName: web`. Aponte para o Service `ciatto-openfindata`, porta 8000,
expondo somente o path **exato** `/mcp`. `/health` fica privado salvo
aprovação específica para exposição via outro match exato. Não use wildcard,
ReferenceGrant amplo, LoadBalancer ou NodePort próprios.

A terminação TLS pública no VeloFlux é **outro gate**: exige autorização exata
do hostname, certificado válido e prova autenticada da rota para a origem
privada. `Accepted`/`ResolvedRefs` do HTTPRoute não provam TLS externo.
Antes de editar a URL no AgentBot, confirme as três chamadas MCP pelo HTTPS
e mantenha a URL anterior para retorno. Após trocar no Sigma, confirme o
resultado IPCA com fonte e verifique que os demais bots continuam sem acesso
ao conector. Se falhar, restaure primeiro a URL anterior; para a infraestrutura,
use o ciclo de retorno aprovado do operador e retire a exposição nova.
