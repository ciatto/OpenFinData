# Primeira admissão do OpenFinData: candidato, não aplicar

[Ops #1187](https://github.com/ciatto/ciatto-ops/issues/1187) · [Operador #961](https://github.com/ciatto/ciatto-ops/pull/961)

`first-create-guard.json` contém dois pares ValidatingAdmissionPolicy/Binding e um
Role local a `ciatto-openfindata-production`. Não contém RoleBinding, ServiceAccount,
ClusterRole, credencial ou mudança no leitor do painel. O Role **não concede**
permissões por si só. O candidato não deve ser aplicado globalmente, nem vinculado
a `ciatto-panel-reader`, ao ServiceAccount padrão ou a qualquer identidade não
qualificada. A instalação do guard e qualquer binding de escritor distinto exigem
o fluxo de autoridade da plataforma e validação independente.

A combinação é proposital: Kubernetes RBAC não limita `create` por
`resourceNames`. Os bindings escopam o guard, de modo fail-closed, ao rótulo
imutável de nome desse namespace. Só interceptam o CREATE de `apps/v1/deployments`
e `v1/services`; não interceptam Pods/ReplicaSets de controladores nem alterações
em objetos existentes. No namespace dedicado, o guard restringe o nome, origem,
imagem, estado pausado, hostname VPS 30 FRONT, segurança do pod e Service privado
TCP 8000. O guard **não** calcula os hashes canônicos: o #961 é a autoridade
para o manifesto completo, revisão da política, provas OCI, aprovação e step-up.

## Validação, antes de qualquer binding produtivo

1. Ambiente isolado com a mesma versão de Kubernetes: valide os dois tipos
   nativos contra OpenAPI, confira ausência de `status.typeChecking.expressionWarnings`,
   e instale o guard no namespace de teste. Não faça dry-run mutante contra
   outro ambiente nem modifique o leitor existente como forma de validar.
2. Exercite dry-run nativo com os dois objetos do bundle vinculado aos recibos
   oficiais. Devem passar. Mude uma propriedade por caso: nome, revisão, réplicas
   positivas, nó legado, token, namespace do host, volume de host, digest,
   container extra, Service LoadBalancer, Service NodePort, IP externo,
   headless, seletor errado, porta errada e UDP. Cada caso deve falhar.
3. Confirme namespace alheio fora do match e SAR negativa para o leitor e para
   operações fora de escopo, inclusive com a identidade escritora aprovada.
   Reexecute a aprovação completa #961, com Deployment pausado e Service
   vinculado ao recibo pai. Não conceda update/delete para esta fase.
4. Depois dos recibos, retire a capacidade de CREATE temporária pelo mecanismo
   autorizado; escala, ingresso e TLS seguem seus controles separados.

**Evidência limitada:** duas entradas positivas e 16 negativas passaram na
simulação offline das expressões e na inspeção do escopo. Compilação CEL tipada
e dry-run nativo ainda são gates; nada foi instalado no cluster.
