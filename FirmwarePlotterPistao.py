"""
Firmware de Controlo em Malha Fechada para Mini Plotter CNC (2 Eixos + Z)
Plataforma: Raspberry Pi Pico (MicroPython)

Arquitetura de Hardware e Controle:
- Eixos X e Y: Motores DC acionados por Ponte H (PWM a 1 kHz) com realimentação
  de posição absoluta via potenciómetros lineares ligados aos ADCs internos.
- Estratégia de Atuação (Pulso Limpo): Aplica pulsos curtos de potência nominal
  seguidos de um intervalo de estabilização (ASSENTAR_MS) antes da leitura do
  ADC, eliminando o ruído eletromagnético das escovas dos motores durante a conversão.
- Eixo Z: Atuador dedicado para elevação (ZU) e descida (ZD) da caneta com
  fim-de-curso ótico (sensor infravermelho).
- Comunicação: Protocolo textual assíncrono via USB Serial (115200 bps) compatível
  com comandos G-Code simplificados (G0, G1), calibração e telemetria.
"""

from machine import Pin, PWM, ADC
import time
import sys
import select

# ==============================================================================
# MAPEAMENTO DE HARDWARE (PINAGEM DA RASPBERRY PI PICO)
# ==============================================================================

# Eixo X (Horizontal): Sensor analógico no GP27 | Ponte H nos pinos GP15 (+) e GP14 (-)
adc_x = ADC(27)
pwm_x1 = PWM(Pin(15))
pwm_x2 = PWM(Pin(14))
pwm_x1.freq(1000)
pwm_x2.freq(1000)

# Eixo Y (Vertical): Sensor analógico no GP26 | Ponte H nos pinos GP17 (+) e GP16 (-)
adc_y = ADC(26)
pwm_y1 = PWM(Pin(17))
pwm_y2 = PWM(Pin(16))
pwm_y1.freq(1000)
pwm_y2.freq(1000)

# Eixo Z (Caneta): Sensor ótico de fim-de-curso no GP13 | Ponte H nos pinos GP10 e GP11
ir_caneta = Pin(13, Pin.IN, Pin.PULL_UP)

# ==============================================================================
# VARIÁVEIS DE CALIBRAÇÃO E ESTADO DOS EIXOS
# ==============================================================================

# Limites de conversão ADC <-> Milímetros (valores padrão ajustáveis via serial)
min_adc_x, max_adc_x = 338, 60038
max_mm_x = 60.0
target_x = 0.0
inv_x = 1  # Fator de inversão de polaridade (1 = normal, -1 = invertido)

min_adc_y, max_adc_y = 202, 59800
max_mm_y = 60.0
target_y = 0.0
inv_y = 1

inv_z = 1

# ==============================================================================
# PARÂMETROS DO CONTROLO EM MALHA FECHADA (MODO PULSO LIMPO)
# ==============================================================================

DEADBAND = 1.0          # Banda morta (tolerância de posicionamento em mm)
FORCA_TOTAL = 65535     # Ciclo de trabalho PWM máximo (16 bits / 100%)
PULSO_MS = 10           # Duração do pulso de acionamento em ms (ajustável via 'PULSO <ms>')
ASSENTAR_MS = 50        # Tempo de estabilização mecânica e elétrica antes da leitura ADC

modo_auto = False       # Indica se a malha fechada está a perseguir uma coordenada alvo


# ==============================================================================
# FUNÇÕES DE ACIONAMENTO DOS ATUADORES (CAMADA DE HARDWARE)
# ==============================================================================

def set_motor_x(direcao_sinal):
    """Aciona a Ponte H do eixo X conforme o sentido solicitado e o fator de inversão."""
    sinal_hw = direcao_sinal * inv_x
    if sinal_hw > 0:
        pwm_x1.duty_u16(FORCA_TOTAL)
        pwm_x2.duty_u16(0)
    elif sinal_hw < 0:
        pwm_x1.duty_u16(0)
        pwm_x2.duty_u16(FORCA_TOTAL)
    else:
        pwm_x1.duty_u16(0)
        pwm_x2.duty_u16(0)


def set_motor_y(direcao_sinal):
    """Aciona a Ponte H do eixo Y conforme o sentido solicitado e o fator de inversão."""
    sinal_hw = direcao_sinal * inv_y
    if sinal_hw > 0:
        pwm_y1.duty_u16(FORCA_TOTAL)
        pwm_y2.duty_u16(0)
    elif sinal_hw < 0:
        pwm_y1.duty_u16(0)
        pwm_y2.duty_u16(FORCA_TOTAL)
    else:
        pwm_y1.duty_u16(0)
        pwm_y2.duty_u16(0)


def desligar_ambos():
    """Interrompe imediatamente a alimentação PWM dos eixos X e Y."""
    pwm_x1.duty_u16(0)
    pwm_x2.duty_u16(0)
    pwm_y1.duty_u16(0)
    pwm_y2.duty_u16(0)


def controlar_z(acao):
    """
    Controla o mecanismo de elevação/descida da caneta (eixo Z) utilizando
    realimentação digital do sensor infravermelho de fim-de-curso.
    """
    fwd, rev = (11, 10) if inv_z == 1 else (10, 11)
    pin_f = Pin(fwd, Pin.OUT)
    pin_r = Pin(rev, Pin.OUT)

    if acao == "ZU":
        # Sobe a caneta até o sensor ótico indicar posição recolhida
        pin_f.value(1)
        pin_r.value(0)
        while ir_caneta.value() == 1:
            pass
        pin_f.value(0)
        pin_r.value(0)
    elif acao == "ZD":
        # Baixa a caneta até o sensor ótico confirmar contacto/curso inferior
        pin_f.value(0)
        pin_r.value(1)
        while ir_caneta.value() == 0:
            pass
        pin_f.value(0)
        pin_r.value(0)


# ==============================================================================
# LEITURA DE SENSORES E CONVERSÃO DE COORDENADAS
# ==============================================================================

def ler_adc_medio(adc_obj):
    """Efetua sobreamostragem (média de 6 leituras) para mitigar ruído analógico."""
    return sum(adc_obj.read_u16() for _ in range(6)) // 6


def adc_para_mm(val, min_a, max_a, max_m):
    """Converte o valor bruto do conversor analógico-digital (0..65535) para milímetros."""
    if max_a == min_a:
        return 0.0
    return ((val - min_a) / (max_a - min_a)) * max_m


# ==============================================================================
# INTERPRETADOR DE COMANDOS SERIAL (HOST <-> MICROCONTROLADOR)
# ==============================================================================

def ler_terminal():
    """Processa comandos recebidos via stdin (USB Serial) de forma não bloqueante."""
    global min_adc_x, max_adc_x, max_mm_x, target_x, inv_x
    global min_adc_y, max_adc_y, max_mm_y, target_y, inv_y
    global inv_z, modo_auto, PULSO_MS

    while select.select([sys.stdin], [], [], 0)[0]:
        cmd = sys.stdin.readline().strip()
        if not cmd:
            continue

        partes = cmd.split()
        op = partes[0].upper()

        # Comandos manuais diretos (Modo Arcade / Ajuste de bancada)
        if op == "U":
            modo_auto = False
            set_motor_y(1)
            print("> UP (100%)")
        elif op == "D":
            modo_auto = False
            set_motor_y(-1)
            print("> DOWN (100%)")
        elif op == "L":
            modo_auto = False
            set_motor_x(-1)
            print("> LEFT (100%)")
        elif op == "R":
            modo_auto = False
            set_motor_x(1)
            print("> RIGHT (100%)")
        elif op == "S":
            modo_auto = False
            desligar_ambos()
            print("> STOP geral acionado.")

        # Controlo do eixo Z (Caneta)
        elif op == "ZU":
            controlar_z("ZU")
            print("ok (Z Subiu)")
        elif op == "ZD":
            controlar_z("ZD")
            print("ok (Z Desceu)")

        # Inversão lógica do sentido dos motores
        elif op == "INVX":
            inv_x *= -1
            print(f"> INVX alterado (Fator: {inv_x})")
        elif op == "INVY":
            inv_y *= -1
            print(f"> INVY alterado (Fator: {inv_y})")
        elif op == "INVZ":
            inv_z *= -1
            print(f"> INVZ alterado (Fator: {inv_z})")

        # Ajuste dinâmico da largura do pulso de atuação
        elif op == "PULSO":
            if len(partes) >= 2:
                try:
                    PULSO_MS = max(8, min(200, int(partes[1])))
                    print(f"> Duração do pulso fixo alterada para {PULSO_MS}ms")
                except Exception:
                    print("> Use: PULSO 20")
            else:
                print(f"> PULSO_MS atual = {PULSO_MS}ms")

        # Rotinas de calibração dos limites físicos da mesa
        elif op == "SETXMIN":
            min_adc_x = ler_adc_medio(adc_x)
            print(f"> ZERO X calibrado! (ADC: {min_adc_x})")
        elif op == "SETYMIN":
            min_adc_y = ler_adc_medio(adc_y)
            print(f"> ZERO Y calibrado! (ADC: {min_adc_y})")
        elif op.startswith("SETXMAX"):
            try:
                max_mm_x = float(partes[1])
                max_adc_x = ler_adc_medio(adc_x)
                print(f"> TOPO X calibrado! (ADC: {max_adc_x} | {max_mm_x}mm)")
            except Exception:
                pass
        elif op.startswith("SETYMAX"):
            try:
                max_mm_y = float(partes[1])
                max_adc_y = ler_adc_medio(adc_y)
                print(f"> TOPO Y calibrado! (ADC: {max_adc_y} | {max_mm_y}mm)")
            except Exception:
                pass

        # Comandos de posicionamento cartesiano G-Code (G0 / G1)
        elif op in ["G0", "G1"]:
            for p in partes:
                if p.upper().startswith("X"):
                    target_x = float(p[1:])
                elif p.upper().startswith("Y"):
                    target_y = float(p[1:])
            desligar_ambos()
            modo_auto = True
            print(f"> G-Code Ativo -> Alvo X:{target_x}mm | Y:{target_y}mm (Pulso: {PULSO_MS}ms)")

        # Relatório de telemetria em tempo real
        elif op == "STATUS":
            val_x = ler_adc_medio(adc_x)
            val_y = ler_adc_medio(adc_y)
            pos_x = adc_para_mm(val_x, min_adc_x, max_adc_x, max_mm_x)
            pos_y = adc_para_mm(val_y, min_adc_y, max_adc_y, max_mm_y)
            print(
                f"X_ADC:{val_x} (Pos:{pos_x:.1f}mm) | "
                f"Y_ADC:{val_y} (Pos:{pos_y:.1f}mm) | "
                f"IR_Z:{ir_caneta.value()} | Pulso:{PULSO_MS}ms | Auto:{modo_auto}"
            )


# ==============================================================================
# CICLO PRINCIPAL DE EXECUÇÃO (MALHA DE CONTROLE)
# ==============================================================================

print("--- FIRMWARE MINI PLOTTER CNC (2 EIXOS + Z | MALHA FECHADA) ---")
passo_num = 0

while True:
    ler_terminal()

    if modo_auto:
        # 1. Aquisição da posição atual em milímetros
        val_x = ler_adc_medio(adc_x)
        val_y = ler_adc_medio(adc_y)

        pos_x = adc_para_mm(val_x, min_adc_x, max_adc_x, max_mm_x)
        pos_y = adc_para_mm(val_y, min_adc_y, max_adc_y, max_mm_y)

        # 2. Cálculo do erro de posicionamento
        erro_x = target_x - pos_x
        erro_y = target_y - pos_y

        ok_x = abs(erro_x) <= DEADBAND
        ok_y = abs(erro_y) <= DEADBAND

        # 3. Verificação de chegada dentro da banda morta
        if ok_x and ok_y:
            desligar_ambos()
            modo_auto = False
            print(f"ok (Alvo atingido -> X:{pos_x:.1f}mm | Y:{pos_y:.1f}mm)")
            continue

        # 4. Determinação do sentido de correção ortogonal
        dir_x = 0 if ok_x else (1 if erro_x > 0 else -1)
        dir_y = 0 if ok_y else (1 if erro_y > 0 else -1)

        # 5. Atuação sequencial por pulso limpo com pausa de estabilização
        if dir_x != 0:
            set_motor_x(dir_x)
            time.sleep_ms(PULSO_MS)
            desligar_ambos()
            time.sleep_ms(ASSENTAR_MS)

        if dir_y != 0:
            set_motor_y(dir_y)
            time.sleep_ms(PULSO_MS)
            desligar_ambos()
            time.sleep_ms(ASSENTAR_MS)

        passo_num += 1
        if passo_num % 3 == 0:
            print(
                f"[PASSO {passo_num}] X:{pos_x:.1f}->{target_x:.1f} (dir:{dir_x:+d}) | "
                f"Y:{pos_y:.1f}->{target_y:.1f} (dir:{dir_y:+d})"
            )

    else:
        time.sleep_ms(10)
