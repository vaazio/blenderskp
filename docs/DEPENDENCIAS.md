# Dependências

Cada seta exige a revisão final do grupo de origem. Dentro de cada grupo vale a coluna de dependências do [cronograma](CRONOGRAMA.md). INF-01 abre a sequência.

```mermaid
flowchart TD
  INF["INF · isolamento da extensão"]
  CTX["CTX · contexto mínimo de edição"]
  INF --> CTX
  UI["UI · janela e barras"]
  INF --> UI
  HUD["HUD · retorno durante o gesto"]
  UI --> HUD
  EVT["EVT · eventos compartilhados"]
  HUD --> EVT
  UND["UND · histórico"]
  EVT --> UND
  NAV["NAV · câmera"]
  EVT --> NAV
  GEO["GEO · vértices e segmentos"]
  CTX --> GEO
  UND --> GEO
  FAC["FAC · faces lógicas"]
  GEO --> FAC
  SNP["SNP · inferências"]
  FAC --> SNP
  NAV --> SNP
  VCB["VCB · campo de medidas"]
  GEO --> VCB
  HUD --> VCB
  UND --> VCB
  SEL["SEL · seleção"]
  SNP --> SEL
  UND --> SEL
  LIN["LIN · Lápis"]
  SEL --> LIN
  VCB --> LIN
  RET["RET · retângulos"]
  LIN --> RET
  CUR["CUR · curvas e polígonos"]
  LIN --> CUR
  ERS["ERS · borracha"]
  SEL --> ERS
  PPL["PPL · Push/Pull"]
  CUR --> PPL
  ERS --> PPL
  RET --> PPL
  OFF["OFF · Offset"]
  CUR --> OFF
  FAC --> OFF
  SEL --> OFF
  MOV["MOV · mover e copiar"]
  FAC --> MOV
  SEL --> MOV
  VCB --> MOV
  ROT["ROT · rotação"]
  MOV --> ROT
  SCL["SCL · escala e espelho"]
  ROT --> SCL
  FOL["FOL · Siga-me"]
  CUR --> FOL
  PPL --> FOL
  INT["INT · interseções"]
  MOV --> INT
  PPL --> INT
  GRP["GRP · grupos e componentes"]
  CTX --> GRP
  SCL --> GRP
  TAG["TAG · organização"]
  GRP --> TAG
  MED["MED · medição"]
  GRP --> MED
  VCB --> MED
  MAT["MAT · materiais"]
  GRP --> MAT
  STY["STY · estilos"]
  MAT --> STY
  LUZ["LUZ · luz e ambiente"]
  STY --> LUZ
  CAM["CAM · câmera humana"]
  GRP --> CAM
  NAV --> CAM
  SEC["SEC · planos de seção"]
  CAM --> SEC
  STY --> SEC
  CEN["CEN · cenas"]
  LUZ --> CEN
  SEC --> CEN
  TAG --> CEN
  SOL["SOL · sólidos"]
  GRP --> SOL
  INT --> SOL
  PRO["PRO · modelagem procedural"]
  FOL --> PRO
  SOL --> PRO
  TER["TER · terreno e classificação"]
  LUZ --> TER
  MED --> TER
  ARQ["ARQ · arquivos"]
  CEN --> ARQ
  EXT["EXT · serviços e extensões"]
  ARQ --> EXT
  IO51["IO51 · intercâmbio 3DS"]
  ARQ --> IO51
  IO52["IO52 · intercâmbio DAE"]
  ARQ --> IO52
  IO53["IO53 · intercâmbio DWG (2D)"]
  ARQ --> IO53
  IO54["IO54 · intercâmbio DWG (3D)"]
  ARQ --> IO54
  IO55["IO55 · intercâmbio DXF (2D)"]
  ARQ --> IO55
  IO56["IO56 · intercâmbio DXF (3D)"]
  ARQ --> IO56
  IO57["IO57 · intercâmbio FBX"]
  ARQ --> IO57
  IO58["IO58 · intercâmbio KMZ"]
  ARQ --> IO58
  IO59["IO59 · intercâmbio OBJ"]
  ARQ --> IO59
  IO60["IO60 · intercâmbio PNG"]
  ARQ --> IO60
  IO61["IO61 · intercâmbio STL"]
  ARQ --> IO61
  IO62["IO62 · intercâmbio VRML"]
  ARQ --> IO62
  IO63["IO63 · intercâmbio XSI"]
  ARQ --> IO63
  PIL["PIL · piloto arquitetônico"]
  EXT --> PIL
  FOL --> PIL
  INT --> PIL
  IO51 --> PIL
  IO52 --> PIL
  IO53 --> PIL
  IO54 --> PIL
  IO55 --> PIL
  IO56 --> PIL
  IO57 --> PIL
  IO58 --> PIL
  IO59 --> PIL
  IO60 --> PIL
  IO61 --> PIL
  IO62 --> PIL
  IO63 --> PIL
  MED --> PIL
  OFF --> PIL
  PRO --> PIL
  TER --> PIL
```
