# ==============================================================================================================
# Proyecto Final: Estacionamiento Automatizado
#
# Equipo 6: - Del Toro Ortíz Juan Pablo Yasbeth
#           - Flores Simbrón Saúl
#           - Robles Chávez Uri
#           - Serrano Cuevas Ingrid Jazmín
#
# Descripción: Representar un sistema de estacionamiento automatizado utilizando sensores, servomotores y métodos
#              de interrupciones y comunicación inalámbrica asíncrona.
#
# Fecha de entrega: 27 de mayo de 2026.
# Grupo: 6                             Semestre 2026-2
# ==============================================================================================================

import machine
import time
import dht
from machine import UART, Pin, I2C
from DIYables_MicroPython_LCD_I2C import LCD_I2C

# ==========================================================
# 1. CONFIGURACIÓN DE HARDWARE Y PINES
# ==========================================================

i2c = I2C(1, sda=Pin(26), scl=Pin(27), freq=400000)
lcd = LCD_I2C(i2c, 0x27, 2, 16)
lcd.backlight_on()
lcd.clear()

sensor_clima = dht.DHT22(Pin(28))

uart_bt = UART(1, baudrate=9600, tx=Pin(4), rx=Pin(5))

pin_trig_in = Pin(18, Pin.OUT)
pin_echo_in = Pin(17, Pin.IN)

pin_trig_out = Pin(1, Pin.OUT)
pin_echo_out = Pin(0, Pin.IN)

boton_entrada = Pin(16, Pin.IN, Pin.PULL_UP)

servo_entrada = machine.PWM(Pin(19))
servo_entrada.freq(50)

servo_salida = machine.PWM(Pin(2))
servo_salida.freq(50)

pines_display = [
    Pin(9, Pin.OUT),   # A
    Pin(10, Pin.OUT),  # B
    Pin(11, Pin.OUT),  # C
    Pin(12, Pin.OUT),  # D
    Pin(13, Pin.OUT),  # E
    Pin(14, Pin.OUT),  # F
    Pin(15, Pin.OUT)   # G
]

numeros_7seg = [
    [1, 1, 1, 1, 1, 1, 0], # 0
    [0, 1, 1, 0, 0, 0, 0], # 1
    [1, 1, 0, 1, 1, 0, 1], # 2
    [1, 1, 1, 1, 0, 0, 1], # 3
    [0, 1, 1, 0, 0, 1, 1], # 4
    [1, 0, 1, 1, 0, 1, 1]  # 5
]

# ==========================================================
# 2. FUNCIONES AUXILIARES
# ==========================================================

def pad16(texto):
    texto = str(texto)
    return texto[:16] + " " * (16 - len(texto))

def imprimir_bt(texto):
    print(texto)
    try:
        uart_bt.write((texto + "\r\n").encode())
    except Exception as e:
        pass

def mostrar_vacantes(num):
    if 0 <= num <= 5:
        valores = numeros_7seg[num]
        for i in range(7):
            pines_display[i].value(valores[i])

def servo_angulo(servo, angulo):
    duty = int(1800 + (angulo * 6200 / 180))
    servo.duty_u16(duty)

def mover_barrera(servo, angulo_destino, angulo_actual, tiempo_segundos):
    pasos = abs(angulo_destino - angulo_actual)
    if pasos == 0:
        return angulo_actual

    retraso = tiempo_segundos / pasos
    paso = 1 if angulo_destino > angulo_actual else -1

    for angulo in range(angulo_actual, angulo_destino + paso, paso):
        servo_angulo(servo, angulo)
        time.sleep(retraso)

    return angulo_destino

def obtener_distancia(p_trig, p_echo):
    p_trig.low()
    time.sleep_us(2)
    p_trig.high()
    time.sleep_us(10)
    p_trig.low()

    duracion = machine.time_pulse_us(p_echo, 1, 30000)
    if duracion < 0:
        return 400.0
    return (duracion * 0.0343) / 2

def obtener_distancia_promedio(p_trig, p_echo, muestras=3):
    lecturas = []
    for _ in range(muestras):
        d = obtener_distancia(p_trig, p_echo)
        if d < 400:
            lecturas.append(d)
        time.sleep_ms(30)

    if len(lecturas) == 0:
        return 400.0
    return sum(lecturas) / len(lecturas)

def actualizar_lcd_estado():
    lcd.set_cursor(0, 0)
    if espacios_libres == 0:
        lcd.print(pad16("ESTAC. LLENO"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Libres: 0/5"))
    else:
        lcd.print(pad16("Estacionamiento"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Libres: {}/5".format(espacios_libres)))

def imprimir_ticket():
    global id_ticket
    try:
        sensor_clima.measure()
        temp = sensor_clima.temperature()
    except:
        temp = 24.0

    imprimir_bt("\n==============================")
    imprimir_bt("     TICKET DE INGRESO        ")
    imprimir_bt("Folio: #{}".format(id_ticket))
    imprimir_bt("Temp. Ambiente: {} C".format(int(temp)))
    imprimir_bt("==============================")
    id_ticket += 1

# ==========================================================
# 3. VARIABLES DE ESTADO
# ==========================================================

espacios_libres = 5
id_ticket = 100

# CORRECCIÓN: Las barreras inician en posición cerrada (0 grados) para levantarse a 90
angulo_entrada = 0
angulo_salida = 0

solicitud_entrada = False
ultimo_tiempo_boton = 0

ESPERA = 0
ABRIR_ENTRADA = 1
ESPERAR_AUTO_ENTRADA = 2
ESPERAR_LIBERAR_ENTRADA = 3
CERRAR_ENTRADA = 4
ABRIR_SALIDA = 5
ESPERAR_LIBERAR_SALIDA = 6
CERRAR_SALIDA = 7
LLENO = 8

estado = ESPERA

# ==========================================================
# 4. INTERRUPCIÓN DEL BOTÓN
# ==========================================================

def irq_boton(pin):
    global solicitud_entrada, ultimo_tiempo_boton
    
    if estado != ESPERA:
        return

    tiempo_actual = time.ticks_ms()

    if time.ticks_diff(tiempo_actual, ultimo_tiempo_boton) > 300:
        solicitud_entrada = True
        ultimo_tiempo_boton = tiempo_actual

boton_entrada.irq(trigger=Pin.IRQ_FALLING, handler=irq_boton)

# ==========================================================
# 5. INICIALIZACIÓN
# ==========================================================

# CORRECCIÓN: Inicializamos los servos físicamente cerrados en 0 grados al arrancar
servo_angulo(servo_entrada, 0)
servo_angulo(servo_salida, 0)

mostrar_vacantes(espacios_libres)

lcd.set_cursor(0, 0)
lcd.print(pad16("Sistema listo"))
lcd.set_cursor(0, 1)
lcd.print(pad16("Libres: 5/5"))

imprimir_bt("--- SISTEMA INICIALIZADO ---")

# ==========================================================
# 6. BUCLE PRINCIPAL CON MÁQUINA DE ESTADOS
# ==========================================================

while True:

    if estado == ESPERA:
        mostrar_vacantes(espacios_libres)

        if solicitud_entrada:
            solicitud_entrada = False
            if espacios_libres > 0:
                estado = ABRIR_ENTRADA
            else:
                estado = LLENO

        distancia_salida = obtener_distancia_promedio(pin_trig_out, pin_echo_out)
        if distancia_salida <= 10.0 and espacios_libres < 5:
            estado = ABRIR_SALIDA

    elif estado == ABRIR_ENTRADA:
        lcd.set_cursor(0, 0)
        lcd.print(pad16("Generando"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Ticket..."))
        
        imprimir_ticket()
        time.sleep(1)

        lcd.set_cursor(0, 0)
        lcd.print(pad16("Entrada"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Abriendo..."))

        # CORRECCIÓN: Abrir la entrada significa levantar la pluma hacia los 90 grados
        angulo_entrada = mover_barrera(servo_entrada, 90, angulo_entrada, 3.0)

        lcd.set_cursor(0, 0)
        lcd.print(pad16("Avance auto"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Entrada..."))
        estado = ESPERAR_AUTO_ENTRADA

    elif estado == ESPERAR_AUTO_ENTRADA:
        distancia_entrada = obtener_distancia_promedio(pin_trig_in, pin_echo_in)
        if distancia_entrada <= 10.0:
            lcd.set_cursor(0, 0)
            lcd.print(pad16("Auto detectado"))
            lcd.set_cursor(0, 1)
            lcd.print(pad16("Cruzando..."))
            estado = ESPERAR_LIBERAR_ENTRADA

    elif estado == ESPERAR_LIBERAR_ENTRADA:
        distancia_entrada = obtener_distancia_promedio(pin_trig_in, pin_echo_in)
        if distancia_entrada > 15.0:
            estado = CERRAR_ENTRADA

    elif estado == CERRAR_ENTRADA:
        lcd.set_cursor(0, 0)
        lcd.print(pad16("Entrada"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Cerrando..."))

        # CORRECCIÓN: Cerrar la entrada significa bajar la pluma de regreso a 0 grados
        angulo_entrada = mover_barrera(servo_entrada, 0, angulo_entrada, 1.0)

        espacios_libres -= 1
        mostrar_vacantes(espacios_libres)
        actualizar_lcd_estado()

        solicitud_entrada = False 
        estado = ESPERA

    elif estado == ABRIR_SALIDA:
        lcd.set_cursor(0, 0)
        lcd.print(pad16("Salida"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Abriendo..."))

        # CORRECCIÓN: Abrir la salida significa levantar la pluma hacia los 90 grados
        angulo_salida = mover_barrera(servo_salida, 90, angulo_salida, 3.0)

        lcd.set_cursor(0, 0)
        lcd.print(pad16("Avance auto"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Salida..."))
        estado = ESPERAR_LIBERAR_SALIDA

    elif estado == ESPERAR_LIBERAR_SALIDA:
        distancia_salida = obtener_distancia_promedio(pin_trig_out, pin_echo_out)
        if distancia_salida > 15.0:
            estado = CERRAR_SALIDA

    elif estado == CERRAR_SALIDA:
        lcd.set_cursor(0, 0)
        lcd.print(pad16("Salida"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Cerrando..."))

        # CORRECCIÓN: Cerrar la salida significa bajar la pluma de regreso a 0 grados
        angulo_salida = mover_barrera(servo_salida, 0, angulo_salida, 1.0)

        espacios_libres += 1
        if espacios_libres > 5:
            espacios_libres = 5

        mostrar_vacantes(espacios_libres)
        actualizar_lcd_estado()

        solicitud_entrada = False
        estado = ESPERA

    elif estado == LLENO:
        lcd.set_cursor(0, 0)
        lcd.print(pad16("ESTAC. LLENO"))
        lcd.set_cursor(0, 1)
        lcd.print(pad16("Espere salida"))
        mostrar_vacantes(0)
        time.sleep(2)
        
        solicitud_entrada = False
        actualizar_lcd_estado()
        estado = ESPERA

    time.sleep_ms(100)