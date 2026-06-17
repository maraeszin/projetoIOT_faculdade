# PRAV-J — Plataforma de Reconhecimento e Autenticação Visual de Jornadas

> **Projeto de Extensão Acadêmica** > **Disciplina:** Aplic. de Cloud, Iot e Indústria 4.0 em Python
> **Instituição:** Universidade Estácio de Sá
> **Status do Projeto:** Concluído

---

## 📄 Sobre o Projeto

O **PRAV-J** é um ecossistema de ponto eletrônico *touchless* (sem contato físico) que integra **Visão Computacional**, **Desenvolvimento Web** e **Internet das Coisas (IoT)**. Desenvolvido como projeto prático extensivo, o sistema substitui métodos tradicionais de autenticação (como cartões RFID ou biometria dactiloscópica) por um fluxo contínuo de reconhecimento facial baseado em inteligência artificial.

O ecossistema é composto por um terminal físico (Totem IoT controlado por Arduino Uno) e uma aplicação web responsiva (Backend em Flask e Frontend SPA) para gerenciamento de recursos humanos e auditoria de registros.

---

## 🏛️ Pilares de Engenharia de Software & Arquitetura

Para atender às exigências acadêmicas de performance, concorrência e resiliência, o sistema foi desenhado sob três pilares arquiteturais principais:

### 1. Desacoplamento via Fila Assíncrona (`Non-Blocking IO`)
Processar algoritmos de visão computacional em tempo real e gerenciar comunicação serial com hardware são tarefas síncronas que geram gargalos de concorrência. No PRAV-J, o laço de captura da câmera (OpenCV) e a escrita na porta Serial do Arduino rodam em threads isoladas. Os dados de disparo são empilhados em uma fila thread-safe (`queue.Queue`), garantindo que a webcam mantenha uma taxa fluida de **30 FPS**, sem congelamentos enquanto o hardware executa bipes ou atualizações de display.

### 2. Máquina de Estados Finita (FSM) Controlada por Rotas
Para otimizar o uso de hardware e processamento do servidor, o ciclo de vida da câmera é governado por uma Máquina de Estados síncrona com o frontend. O painel administrativo foi construído no modelo **SPA (Single Page Application)**. Quando o administrador navega por abas gerenciais, as APIs de sessão injetam o estado `"desativado"`, colocando a thread da webcam em hibernação (*idling*). A câmera é ativada exclusivamente via override automático quando a rota `/terminal` é requisitada.

### 3. Filtro Anti-Flood e Consistência Serial
O buffer de recepção serial do Arduino Uno possui uma limitação física de 64 bytes. O backend em Python implementa um filtro de redundância que impede o envio repetitivo de instruções lidas no mesmo segundo. Isso evita o estouro de memória (*buffer overflow*) no microcontrolador e elimina a corrupção de caracteres no visor LCD.

---

## 🛠️ Tecnologias e Componentes

### Camada de Software (Stack Tecnológica)
* **Linguagem Base:** Python 3
* **Visão Computacional:** OpenCV (Detecção de faces via Haar Cascades e Reconhecimento via algoritmo estatístico **LBPH - Local Binary Patterns Histograms**)
* **Backend / API REST:** Flask
* **Banco de Dados:** SQLite (Persistência local relacional)
* **Frontend:** HTML5, CSS3 Dinâmico (Variáveis CSS) e JavaScript Nativo (ES6+ assíncrono com Fetch API)

### Camada de Hardware (Totem IoT)
* **Microcontrolador:** Arduino Uno R3
* **Display:** LCD 16x2 com mapeamento via biblioteca `LiquidCrystal`
* **Atuadores Visuais:** LEDs difusos (Verde para Sucesso / Vermelho para Erro ou Bloqueio)
* **Atuador Sonoro:** Buzzer Ativo (Frequências dinâmicas para respostas acústicas diferenciadas)

---

## 🔧 Esquema de Conexões do Hardware (Pinout)

Caso necessite replicar o circuito físico do totem, as conexões do Arduino Uno foram mapeadas da seguinte forma:

| Componente | Pino Arduino | Função |
| :--- | :--- | :--- |
| **LED Verde** | `Pino 2` | Indicador visual de ponto registrado com sucesso |
| **LED Vermelho** | `Pino 3` | Indicador visual de acesso negado / limite atingido / timeout |
| **Buzzer Ativo** | `Pino 4` | Resposta sonora (Bipes agudos de sucesso / Bipe grave de erro) |
| **Display LCD 16x2** | `Pinos 7, 8, 9, 10, 11, 12` | Interface de texto para o usuário (Modo de Espera / Instruções / Respostas) |

---

## 🚀 Funcionalidades Implementadas

* **Reconhecimento Facial Touchless:** Validação biométrica dinâmica com cálculo de limiar (*threshold*) rígido contra falsos positivos.
* **Timeout de Segurança:** Interrupção automática do loop e disparo de alerta sonoro se um rosto desconhecido permanecer travado na câmera por mais de 10 segundos.
* **Regras de Negócio de RH:** Bloqueio automático de registros duplicados e validação do status de ativação do funcionário direto no banco de dados.
* **Exclusão em Lote (Bulk Delete):** Interface administrativa com checkboxes integrados para expurgo seguro e rápido de registros inconsistentes ou duplicados.
* **Exportação Ger
