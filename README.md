# Mini Plotter CNC Cartesiana (2 Eixos + Z) em Malha Fechada

Sistema completo de manufatura aditiva/gráfica em miniatura (área útil de $60 \times 60\text{ mm}$), desenvolvido com arquitetura de controle em malha fechada sobre microcontrolador **Raspberry Pi Pico** (MicroPython) e suíte desktop integrada em **Python** para supervisão, calibração e geração de trajetórias **G-Code** (CAM).

<p align="center">
  <img src="Imagens/Montagem%20Concluida.jpeg" alt="Protótipo Final Montado" width="48%" />
  <img src="Imagens/Modelo%203D%20concluído.jpeg" alt="Modelo CAD 3D do Projeto" width="48%" />
</p>

---

## 1. Visão Geral da Arquitetura

Diferente de plotters convencionais baseadas em motores de passo em malha aberta, este projeto emprega **atuadores lineares de corrente contínua (DC)** acoplados a **potenciômetros lineares** para realimentação absoluta de posição, eliminando a perda de passos e dispensando chaves de *homing* nos eixos planares ($X$ e $Y$).

### Principais Características Técnicas
* **Controle em Malha Fechada (*Pulso Limpo*):** Acionamento PWM de $1\text{ kHz}$ por Ponte H com pulsos discretos de largura configurável (`PULSO_MS`), seguidos de janela de estabilização eletromagnética (`ASSENTAR_MS`) antes da amostragem analógica (sobremostragem de 6 leituras por eixo), evitando interferência de ruído das escovas dos motores no ADC.
* **Eixo Z com Realimentação Ótica:** Mecanismo dedicado para elevação (`ZU`) e descida (`ZD`) da caneta monitorado por sensor infravermelho de fim-de-curso.
* **Protocolo Serial Assíncrono:** Comunicação USB Serial ($115200\text{ bps}$) baseada em comandos ASCII legíveis, compatível com instruções G-Code simplificadas (`G0`, `G1`), rotinas de calibração em tempo real e confirmação de execução (*handshake* `ok`).
* **Suíte Desktop Integrada:** Ferramentas gráficas independentes para operação/calibração (`PlotterInterface.py`), vetorização monocromática estilo *stencil* (`Posterizador.py`) e separação cromática multi-camada (`SeparaCor.py`).

---

## 2. Estrutura do Repositório

```text
MiniPlotter/
├── FirmwarePlotterPistao.py   # Firmware MicroPython para Raspberry Pi Pico
├── PlotterInterface.py        # Terminal gráfico de controle, calibração e envio de G-Code
├── Posterizador.py            # Módulo CAM de vetorização Stencil (Marching Squares + RDP)
├── SeparaCor.py               # Módulo CAM de quantização K-Means e separação por cores
├── CortesPeçasLaser/          # Arquivos SVGs de todas as peças deitadas
├── Imagens/                   # Registros fotográficos de hardware, CAD, interfaces e testes
└── README.md                  # Documentação técnica do projeto
```

---

## 3. Hardware e Construção Mecânica

### Mapeamento de Pinagem (Raspberry Pi Pico)

| Subsistema | Sinal / Função | Pino GPIO | Observação Técnica |
| :--- | :--- | :---: | :--- |
| **Eixo X** | Sensor de Posição (Potenciômetro) | `GP27` (`ADC1`) | Leitura 16-bit (`0..65535`) mapeada em $\text{mm}$ |
| **Eixo X** | Ponte H — Sentido Positivo (`+`) | `GP15` (`PWM`) | Frequência portadora: $1000\text{ Hz}$ |
| **Eixo X** | Ponte H — Sentido Negativo (`-`) | `GP14` (`PWM`) | Frequência portadora: $1000\text{ Hz}$ |
| **Eixo Y** | Sensor de Posição (Potenciômetro) | `GP26` (`ADC0`) | Leitura 16-bit (`0..65535`) mapeada em $\text{mm}$ |
| **Eixo Y** | Ponte H — Sentido Positivo (`+`) | `GP17` (`PWM`) | Frequência portadora: $1000\text{ Hz}$ |
| **Eixo Y** | Ponte H — Sentido Negativo (`-`) | `GP16` (`PWM`) | Frequência portadora: $1000\text{ Hz}$ |
| **Eixo Z** | Ponte H — Acionamento Caneta | `GP10` / `GP11` | Controle digital bidirecional (`ZU` / `ZD`) |
| **Eixo Z** | Sensor Ótico de Fim-de-Curso (IR) | `GP13` (`IN`) | Configurado com `PULL_UP` interno |

### Detalhes de Montagem e Eletrônica

| Visão Geral da Estrutura | Cinemática e Atuador Linear | Placa de Circuito Impresso (PCB) |
| :---: | :---: | :---: |
| <img src="Imagens/Detalhe%20montagem.jpeg" alt="Detalhe de Montagem 1" width="240"/> | <img src="Imagens/Vista%20Interna%20do%20atuador%20linear.jpeg" alt="Vista Interna do Atuador Linear" width="240"/> | <img src="Imagens/PcbMontada.jpeg" alt="PCB Montada" width="240"/> |
| <img src="Imagens/Detalhe%20montagem%202.jpeg" alt="Detalhe de Montagem 2" width="240"/> | <img src="Imagens/Detalhe%20montagem%203.jpeg" alt="Detalhe de Montagem 3" width="240"/> | <img src="Imagens/PcbVisaoInferior.jpeg" alt="Visão Inferior da PCB" width="240"/> |
| <img src="Imagens/Detalhe%20montagem%204.jpeg" alt="Detalhe de Montagem 4" width="240"/> | <img src="Imagens/Detalhe%20montagem%205.jpeg" alt="Detalhe de Montagem 5" width="240"/> | — |

---

## 4. Ecossistema de Software (Host Desktop)

### 4.1. `PlotterInterface.py` — Supervisão, Calibração e Execução G-Code
Interface de operação dividida em três módulos funcionais com persistência automática em `PlotterConf.json`:
* **Setup & Modo Arcade:** Inversão lógica de polaridade dos motores (`INVX`, `INVY`, `INVZ`), calibração dos extremos físicos (`SETXMIN`, `SETXMAX`, `SETYMIN`, `SETYMAX`) e controle manual direto via teclado com filtro anti-repetição.
* **Terminal Serial:** Monitoramento bidirecional em tempo real (`HOST <-> PICO`) com carimbo de tempo em milissegundos e histórico de comandos.
* **Compilador e Preview de G-Code:** Enquadramento automático na área útil da mesa, espelhamento de eixos, visualização vetorial progressiva e envio sincronizado bloco a bloco.

<p align="center">
  <img src="Imagens/PlotterInterface.png" alt="Interface de Controle da Plotter" width="65%" />
</p>

### 4.2. `Posterizador.py` — Vetorização Stencil (CAM Monocromático)
Converte imagens raster (`PNG`, `JPG`, `BMP`) em trajetórias vetoriais prontas para plotagem:
* Suavização por filtro de mediana (*efeito Cutout*) e binarização ajustável.
* Extração de isolinhas sub-pixel via **Marching Squares** e encadeamento topológico.
* Simplificação geométrica **Ramer-Douglas-Peucker (RDP)**, modo ortogonal ($90^\circ$), hachura interna *boustrophedon* e otimização de percurso por vizinho mais próximo.

<p align="center">
  <img src="Imagens/Posterizador.png" alt="Módulo CAM Posterizador Stencil" width="65%" />
</p>

### 4.3. `SeparaCor.py` — Segmentação Cromática Multi-Camada
Permite a reprodução de imagens coloridas através de múltiplas passadas com troca de caneta:
* Quantização de cores via algoritmo **K-Means** ordenado por luminância perceptual (do tom mais claro ao mais escuro, evitando borrões por sobreposição).
* Exportação automatizada de arquivos individuais (`01_COR_arquivo.gcode`, `02_COR_arquivo.gcode`, ...) com travamento de *bounding box* para garantir o alinhamento exato entre camadas.
* Modo alternativo de **Hachura por Tom** para simulação de escala de cinza com caneta única.

<p align="center">
  <img src="Imagens/SeparaCor.png" alt="Módulo CAM Separador de Cores" width="65%" />
</p>

---

## 5. Resultados Experimentais (Testes de Plotagem)

Abaixo estão registros de ensaios realizados diretamente na mesa de $60 \times 60\text{ mm}$, validando a repetibilidade da malha fechada, o registro multi-camada e a fidelidade dos algoritmos de vetorização:

| Teste 1 (Retrato Vetorial) | Teste 2 (Separação Cromática) | Teste 3 (Camadas Múltiplas) | Teste 4 (Detalhe de Traço) |
| :---: | :---: | :---: | :---: |
| <img src="Imagens/AnaSimone.jpeg" alt="Teste de Plotagem 1" width="190"/> | <img src="Imagens/BradPit.jpeg" alt="Teste de Plotagem 2" width="190"/> | <img src="Imagens/MarilynMonroe.jpeg" alt="Teste de Plotagem 3" width="190"/> | <img src="Imagens/MarilynMonroe2.jpeg" alt="Teste de Plotagem 4" width="190"/> |

---

## 6. Instalação e Execução

### Requisitos de Ambiente (Host)
* **Python 3.10+**
* Bibliotecas padrão (`tkinter`, `json`, `threading`, `math`)
* Dependências externas:
  ```bash
  pip install pyserial pillow
  ```

### Passo a Passo de Operação
1. **Firmware:** Grave o arquivo `FirmwarePlotterPistao.py` como `main.py` na **Raspberry Pi Pico** utilizando o Thonny IDE ou `mpremote`.
2. **Geração de Trajetória:** Execute `python3 Posterizador.py` ou `python3 SeparaCor.py` para converter uma imagem e exportar o(s) arquivo(s) `.gcode`.
3. **Execução na Plotter:** Inicie `python3 PlotterInterface.py`, selecione a porta serial (ex.: `/dev/ttyACM0` no Linux ou `COMx` no Windows), clique em **CONECTAR**, carregue o `.gcode` na aba `[ 03 // G-CODE & DESENHO ]` e clique em **INICIAR DESENHO**.

---

## 7. Referência Rápida do Protocolo Serial

| Comando | Parâmetros | Descrição |
| :--- | :--- | :--- |
| `G0` / `G1` | `X<mm> Y<mm>` | Move os eixos até a coordenada cartesiana alvo em malha fechada |
| `ZU` / `ZD` | — | Eleva (`ZU`) ou abaixa (`ZD`) a caneta até o acionamento do sensor ótico |
| `U` / `D` / `L` / `R` | — | Acionamento manual contínuo dos motores (Modo Arcade / Bancada) |
| `S` | — | Parada de emergência imediata (zera ciclo PWM de todos os motores) |
| `PULSO` | `<ms>` | Define a duração do pulso de atuação em milissegundos (`8` a `200 ms`) |
| `SETXMIN` / `SETYMIN` | — | Registra a leitura atual do ADC como origem ($0.0\text{ mm}$) do eixo |
| `SETXMAX` / `SETYMAX` | `<mm>` | Registra a leitura atual do ADC como curso máximo em milímetros |
| `INVX` / `INVY` / `INVZ` | — | Inverte o sentido lógico de acionamento do respectivo eixo |
| `STATUS` | — | Retorna leituras brutas dos ADCs, posição atual em $\text{mm}$ e estado do sensor Z |
```

O `README.md` está pronto para ser salvo na raiz da pasta `MiniPlotter/` e enviado diretamente para o GitHub — todas as 17 imagens da pasta `Imagens/` já estão vinculadas em galerias organizadas!
