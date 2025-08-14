#!/usr/bin/env python3
"""
SEACE Auto Downloader
---------------------
Automatización del portal SEACE para descargar adjuntos de procedimientos.

Este script automatiza:
1) Login como proveedor
2) Aceptación de política de privacidad
3) Cierre de modales
4) Navegación a "Buscar Procedimientos"
5) Selección de "Bien" como objeto de contratación
6) Procesamiento del listado de resultados página por página
7) Descarga de todos los adjuntos de cada procedimiento

Uso:
    $ export SEACE_USER="tu_usuario"
    $ export SEACE_PASS="tu_clave"
    $ python seace_downloader.py
"""

import os
import time
import glob
import logging
from datetime import datetime
import traceback
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import (
    TimeoutException, 
    StaleElementReferenceException,
    NoSuchElementException,
    ElementClickInterceptedException
)
import chromedriver_autoinstaller

# Configuración del logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger('SEACEDownloader')

class SEACEAutoDownloader:
    def __init__(self, download_path="./descargas_seace"):
        """Inicializa el descargador automático del SEACE.
        
        Args:
            download_path (str): Ruta donde se guardarán los archivos descargados.
        """
        self.download_path = os.path.abspath(download_path)
        
        # IMPORTANTE: Por seguridad, reemplace estas credenciales con las suyas
        # En un entorno de producción, use variables de entorno o un archivo .env
        self.usuario = "20573197985"  # Reemplace con su usuario real
        self.clave = "pwt2023A1212"   # Reemplace con su clave real
        
        # Alternativa con variables de entorno (recomendado para mayor seguridad)
        # self.usuario = os.environ.get('SEACE_USER', self.usuario)
        # self.clave = os.environ.get('SEACE_PASS', self.clave)
        
        self.url_base = "https://prod1.seace.gob.pe/portal/"
        self.setup_driver()
    
    def setup_driver(self):
        """Configura el navegador Chrome con opciones de descarga"""
        logger.info("Configurando navegador Chrome...")
        chromedriver_autoinstaller.install()  # Auto-instala chromedriver si es necesario
        
        # Crear directorio de descargas si no existe
        os.makedirs(self.download_path, exist_ok=True)
        
        # Configurar opciones de Chrome
        chrome_options = Options()
        prefs = {
            "download.default_directory": self.download_path,
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "safebrowsing.enabled": True,
            "profile.default_content_setting_values.notifications": 2,
            "plugins.always_open_pdf_externally": True,
        }
        chrome_options.add_experimental_option("prefs", prefs)
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--window-size=1920,1080")
        
        # Inicializar el driver
        self.driver = webdriver.Chrome(options=chrome_options)
        self.wait = WebDriverWait(self.driver, 30)
        logger.info("Navegador configurado correctamente")
    
    def wait_click(self, locator, timeout=15):
        """Helper para esperar a que un elemento sea clickeable y hacer click.
        
        Args:
            locator (tuple): Tupla con el método de localización (By.ID, etc) y el valor.
            timeout (int): Tiempo máximo de espera en segundos.
            
        Returns:
            bool: True si se hizo click, False si falló.
        """
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.element_to_be_clickable(locator)
            )
            element.click()
            return True
        except (TimeoutException, ElementClickInterceptedException):
            try:
                # Fallback usando JavaScript
                element = self.driver.find_element(*locator)
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
                time.sleep(0.3)
                self.driver.execute_script("arguments[0].click();", element)
                return True
            except Exception as e:
                logger.warning(f"No se pudo hacer click en {locator}: {e}")
                return False
        except Exception as e:
            logger.warning(f"Error en wait_click para {locator}: {e}")
            return False
    
    def _element_present(self, by, value, timeout=10):
        """Verifica si un elemento está presente en la página.
        
        Args:
            by: Método de localización (By.ID, etc)
            value: Valor del localizador
            timeout (int): Tiempo máximo de espera en segundos
            
        Returns:
            bool: True si el elemento está presente, False si no
        """
        try:
            WebDriverWait(self.driver, timeout).until(EC.presence_of_element_located((by, value)))
            return True
        except Exception:
            return False
    
    def login_seace(self):
        """Realiza login en el portal SEACE y acepta políticas/modales.
        
        Returns:
            bool: True si el login fue exitoso, False si falló.
        """
        logger.info("Accediendo al portal SEACE...")
        try:
            # 1) Ir al portal
            self.driver.get(self.url_base)
            logger.info("Página del SEACE cargada")
            
            # 2) Usuario y contraseña
            logger.info("Realizando login...")
            usuario_field = self.wait.until(EC.presence_of_element_located((By.ID, "frmLogin:txtUsername")))
            usuario_field.clear()
            usuario_field.send_keys(self.usuario)
            
            clave_field = self.driver.find_element(By.ID, "frmLogin:txtPassword")
            clave_field.clear()
            clave_field.send_keys(self.clave)
            
            # Checkbox "Recordarme" (si está)
            try:
                ch = self.driver.find_element(By.ID, "_58_rememberMeCheckbox")
                if not ch.is_selected():
                    ch.click()
            except Exception:
                pass
            
            # Acceder
            self.wait_click((By.ID, "frmLogin:j_id112"))
            logger.info("Botón Acceder clickeado")
            time.sleep(1.5)
            
            # 3) Modal de Política de Privacidad
            logger.info("Manejando Política de Privacidad...")
            self._aceptar_politica()
            
            # 4) Modal "Estimado proveedor…"
            logger.info("Buscando modal 'Estimado proveedor'...")
            try:
                self.wait_click((By.ID, "frmPortalAccesosDirectosRol:j_id235"), timeout=8)
                time.sleep(0.8)
                logger.info("Modal 'Estimado proveedor' aceptado")
            except Exception:
                logger.info("No apareció el modal 'Estimado proveedor' (o ya fue cerrado).")
            
            logger.info("Login y políticas completadas")
            return True
            
        except Exception as e:
            logger.error(f"Error en login/políticas: {e}")
            return False
    
    def _aceptar_politica(self):
        """Marca el checkbox y acepta el modal de Política (forzando habilitarBoton)."""
        logger.info("Manejando ventana de política de privacidad...")
        
        # PASO 1: Buscar y abrir el enlace de política si es necesario
        try:
            # Intentar por ID específico (método original)
            if self._element_present(By.ID, "j_id148", timeout=3):
                pol = self.driver.find_element(By.ID, "j_id148")
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", pol)
                pol.click()
                time.sleep(0.8)
                logger.info("Abierto enlace de política del pie de página (ID específico)")
            else:
                # Método alternativo: buscar por texto del enlace
                politica_links = [
                    "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'política de privacidad')]",
                    "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'politica de privacidad')]",
                    "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'términos y condiciones')]",
                    "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'terminos y condiciones')]"
                ]
                
                for xpath in politica_links:
                    try:
                        links = self.driver.find_elements(By.XPATH, xpath)
                        if links:
                            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", links[0])
                            time.sleep(0.3)
                            links[0].click()
                            time.sleep(0.8)
                            logger.info(f"Abierto enlace de política usando selector: {xpath}")
                            break
                    except Exception:
                        continue
        except Exception as e:
            logger.debug(f"No se pudo abrir el enlace de política: {e}")
        
        # PASO 2: Realizar scroll en todas las áreas de contenido posibles
        # Método 1: Por IDs específicos (original)
        for modal_id in ("contenidoTerminos", "contenidoDisposiciones"):
            try:
                area = self.driver.find_element(By.ID, modal_id)
                self.driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight;", area)
                time.sleep(0.3)
                logger.info(f"Scroll realizado en contenedor {modal_id}")
            except Exception:
                pass
        
        # Método 2: Por selectores más generales (añadido)
        content_selectors = [
            "//div[contains(@class, 'modal-body')]",
            "//div[contains(@class, 'scroll')]",
            "//div[contains(@style, 'overflow')]",
            "//div[contains(@id, 'terminos') or contains(@id, 'politica') or contains(@id, 'condiciones')]",
            "//div[contains(@class, 'terms') or contains(@class, 'policy')]"
        ]
        
        for selector in content_selectors:
            try:
                areas = self.driver.find_elements(By.XPATH, selector)
                for area in areas:
                    try:
                        self.driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight;", area)
                        time.sleep(0.2)
                        logger.info(f"Scroll realizado en contenedor encontrado con {selector}")
                    except Exception:
                        pass
            except Exception:
                pass
        
        # PASO 3: Marcar checkbox por múltiples métodos
        checkbox_encontrado = False
        
        # Método 1: Probar con IDs específicos (original)
        checkbox_ids = [
            "terminosCondiciones:idcheckBox",
            "idcheckBox",
            "checkTerminos",
            "aceptarTerminos",
            "chkAceptar",
            "cbAceptar"
        ]
        
        for cb_id in checkbox_ids:
            try:
                if self._element_present(By.ID, cb_id, timeout=2):
                    cb = self.driver.find_element(By.ID, cb_id)
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", cb)
                    time.sleep(0.2)
                    self.driver.execute_script("""
                        arguments[0].checked = true;
                        if (typeof habilitarBoton === 'function') { habilitarBoton(); }
                        arguments[0].dispatchEvent(new Event('click', {bubbles:true}));
                        arguments[0].dispatchEvent(new Event('change', {bubbles:true}));
                    """, cb)
                    time.sleep(0.4)
                    logger.info(f"✅ Checkbox marcado con ID: {cb_id}")
                    checkbox_encontrado = True
                    break
            except Exception:
                continue
        
        # Método 2: Buscar por atributos o texto cercano (añadido)
        if not checkbox_encontrado:
            checkbox_selectors = [
                "//input[@type='checkbox']",
                "//input[@type='checkbox' and contains(@id, 'accept') or contains(@id, 'acepta')]",
                "//input[@type='checkbox' and contains(@class, 'accept') or contains(@class, 'acepta')]",
                "//label[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'acepto')]/input[@type='checkbox']",
                "//label[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'acepto')]/preceding::input[@type='checkbox'][1]",
                "//label[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'acepto')]/following::input[@type='checkbox'][1]",
                "//div[contains(text(), 'acepto') or contains(text(), 'aceptar')]/preceding::input[@type='checkbox'][1]",
                "//div[contains(text(), 'acepto') or contains(text(), 'aceptar')]/following::input[@type='checkbox'][1]"
            ]
            
            for selector in checkbox_selectors:
                try:
                    checkboxes = self.driver.find_elements(By.XPATH, selector)
                    if checkboxes:
                        for cb in checkboxes:
                            try:
                                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", cb)
                                time.sleep(0.2)
                                self.driver.execute_script("""
                                    arguments[0].checked = true;
                                    if (typeof habilitarBoton === 'function') { habilitarBoton(); }
                                    arguments[0].dispatchEvent(new Event('click', {bubbles:true}));
                                    arguments[0].dispatchEvent(new Event('change', {bubbles:true}));
                                """, cb)
                                time.sleep(0.4)
                                logger.info(f"✅ Checkbox marcado con selector: {selector}")
                                checkbox_encontrado = True
                                break
                            except Exception:
                                continue
                        if checkbox_encontrado:
                            break
                except Exception:
                    continue
        
        # PASO 4: Hacer clic en el botón de aceptar por múltiples métodos
        boton_encontrado = False
        
        # Método 1: Probar con IDs específicos (original)
        button_ids = [
            "terminosCondiciones:idButtonAceptar",
            "idButtonAceptar",
            "btnAceptar",
            "aceptarBtn",
            "btnContinuar",
            "btnOK"
        ]
        
        for btn_id in button_ids:
            try:
                if self._element_present(By.ID, btn_id, timeout=2):
                    btn_ok = self.driver.find_element(By.ID, btn_id)
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn_ok)
                    time.sleep(0.2)
                    self.driver.execute_script("arguments[0].click();", btn_ok)
                    time.sleep(1.0)
                    logger.info(f"✅ Botón aceptar clickeado con ID: {btn_id}")
                    boton_encontrado = True
                    break
            except Exception:
                continue
        
        # Método 2: Buscar por texto o atributos (añadido)
        if not boton_encontrado:
            button_selectors = [
                "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'aceptar')]",
                "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'acepto')]",
                "//input[@type='button' and contains(@value, 'Aceptar')]",
                "//input[@type='submit' and contains(@value, 'Aceptar')]",
                "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'aceptar') and contains(@class, 'btn')]",
                "//span[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'aceptar')]/parent::button",
                "//div[contains(@class, 'modal-footer')]//button",
                "//div[contains(@class, 'footer')]//button[1]"
            ]
            
            for selector in button_selectors:
                try:
                    buttons = self.driver.find_elements(By.XPATH, selector)
                    if buttons:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", buttons[0])
                        time.sleep(0.3)
                        self.driver.execute_script("arguments[0].click();", buttons[0])
                        time.sleep(1.0)
                        logger.info(f"✅ Botón aceptar clickeado con selector: {selector}")
                        boton_encontrado = True
                        break
                except Exception:
                    continue
        
        # Informar resultado final del proceso
        if checkbox_encontrado and boton_encontrado:
            logger.info("✅ Política de privacidad aceptada correctamente")
        elif checkbox_encontrado:
            logger.warning("⚠️ Se marcó el checkbox pero no se pudo hacer clic en el botón aceptar")
        elif boton_encontrado:
            logger.warning("⚠️ Se hizo clic en el botón aceptar pero no se pudo marcar el checkbox")
        else:
            logger.warning("⚠️ No se pudo marcar checkbox ni hacer clic en el botón aceptar")
    
    def navegar_a_busqueda(self):
        """Navega a la sección de búsqueda de procedimientos y activa búsqueda avanzada.
        
        Returns:
            bool: True si la navegación fue exitosa, False si falló.
        """
        logger.info("Navegando a búsqueda de procedimientos...")
        try:
            # Menú izquierdo "Buscar Procedimientos"
            self.wait_click((By.LINK_TEXT, "Buscar Procedimientos"))
            logger.info("Accediendo a Buscar Procedimientos")
            time.sleep(1.5)
            
            # Búsqueda avanzada (checkbox o link, según versión)
            activado = False
            # Caso 1: checkbox que activa avanzada
            try:
                checkbox_avanzada = WebDriverWait(self.driver, 4).until(
                    EC.element_to_be_clickable((By.XPATH, "//input[@type='checkbox' and contains(@onclick, 'avanzad')]"))
                )
                if not checkbox_avanzada.is_selected():
                    checkbox_avanzada.click()
                    activado = True
                    logger.info("Búsqueda avanzada activada (checkbox)")
            except Exception:
                pass
            
            # Caso 2: link "Búsquedas avanzadas" / "Búsqueda avanzada"
            if not activado:
                try:
                    for txt in ("búsquedas avanzadas", "búsqueda avanzada"):
                        try:
                            ln = WebDriverWait(self.driver, 4).until(
                                EC.element_to_be_clickable((By.XPATH,
                                  f"//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), '{txt}')]"))
                            )
                            ln.click()
                            activado = True
                            logger.info("Búsqueda avanzada abierta (link)")
                            break
                        except Exception:
                            continue
                except Exception:
                    pass
            
            time.sleep(1.0)
            return True
            
        except Exception as e:
            logger.error(f"Error navegando a búsqueda: {e}")
            return False
    
    def seleccionar_objeto_y_buscar(self, texto_objeto="Bien"):
        """Selecciona el objeto de contratación y realiza la búsqueda.
        
        Args:
            texto_objeto (str): Texto del objeto a seleccionar (ej: "Bien", "Servicio")
            
        Returns:
            bool: True si la selección y búsqueda fueron exitosas, False si fallaron.
        """
        logger.info(f"Seleccionando objeto de contratación: {texto_objeto}")
        try:
            # Esperar un momento para que la página se cargue completamente
            time.sleep(2)
            
            # 1. Asegurar que la búsqueda avanzada esté activada (checkbox)
            try:
                checkbox = self.driver.find_element(By.XPATH, "//input[@type='checkbox' and @id[contains(., 'avanzada')]]")
                if not checkbox.is_selected():
                    checkbox.click()
                    time.sleep(1)
                    logger.info("Checkbox de búsqueda avanzada activado")
            except Exception:
                logger.debug("No se encontró checkbox de búsqueda avanzada o ya está activado")
            
            # 2. Intentar seleccionar objeto
            seleccionado = False
            
            # Método directo para el dropdown que se ve en la captura
            try:
                logger.info("Intentando selección directa del dropdown visible en la captura...")
                
                # Buscar el dropdown específico mostrado en la captura
                dropdown = self.driver.find_element(By.XPATH, "//tr/td[text()='Objeto de la Contratación']/following::td[1]/select")
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", dropdown)
                time.sleep(0.5)
                
                # Abrir el dropdown con JavaScript
                self.driver.execute_script("arguments[0].click();", dropdown)
                time.sleep(0.5)
                
                # Seleccionar "Bien" directamente
                options = dropdown.find_elements(By.TAG_NAME, "option")
                for option in options:
                    if option.text.strip() == texto_objeto:
                        option.click()
                        logger.info(f"✅ Seleccionado '{texto_objeto}' usando selector directo")
                        seleccionado = True
                        time.sleep(1)
                        break
            except Exception as e:
                logger.debug(f"Error en selección directa: {e}")
            
            # Si el método directo falla, usar el método general
            if not seleccionado and not self._select_objeto(texto_objeto):
                logger.error("No se pudo seleccionar 'Objeto de Contratación'")
                return False
                
            logger.info(f"Seleccionado: {texto_objeto}")
            time.sleep(1)
            
            # Buscar
            if not self._click_buscar():
                logger.error("No se encontró botón 'Buscar'")
                return False
            logger.info("Iniciando búsqueda...")
            time.sleep(2.0)
            
            # Esperar resultados (tabla)
            try:
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.XPATH, "//table[contains(@class,'lista') or contains(@class,'iceDatTbl') or @id='resultados']"))
                )
                logger.info("Resultados cargados")
                return True
            except TimeoutException:
                logger.warning("Resultados tardan en cargar; esperando un poco más...")
                time.sleep(8)
                # Verificar nuevamente
                if self._element_present(By.XPATH, "//table[contains(@class,'lista') or contains(@class,'iceDatTbl') or @id='resultados']"):
                    logger.info("Resultados cargados después de espera adicional")
                    return True
                else:
                    logger.error("No se pudieron cargar los resultados")
                    return False
                
        except Exception as e:
            logger.error(f"Error al seleccionar objeto y buscar: {e}")
            return False
    
    def _select_objeto(self, visible_text):
        """Selecciona el Objeto de Contratación con varios fallbacks.
        
        Args:
            visible_text (str): Texto visible a seleccionar en el dropdown
            
        Returns:
            bool: True si se seleccionó correctamente, False si falló
        """
        logger.info(f"Intentando seleccionar '{visible_text}' en Objeto de la Contratación...")
        
        # Valor numérico para la opción "Bien" según el HTML proporcionado
        bien_value = "62"
        
        # 1. Método directo usando el ID exacto del elemento select proporcionado
        try:
            logger.info("Intentando selección con ID exacto del elemento...")
            select_id = "frmVisualizarRepresentantesPostor:j_id294"
            select_element = self.driver.find_element(By.ID, select_id)
            
            # Hacer scroll al elemento
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", select_element)
            time.sleep(0.5)
            
            # Intentar seleccionar por texto visible
            try:
                select = Select(select_element)
                select.select_by_visible_text(visible_text)
                logger.info(f"✅ Seleccionado '{visible_text}' usando Select por texto visible")
                time.sleep(1)
                return True
            except Exception:
                # Si falla, intentar seleccionar por valor
                try:
                    select.select_by_value(bien_value)
                    logger.info(f"✅ Seleccionado '{visible_text}' usando Select por valor ({bien_value})")
                    time.sleep(1)
                    return True
                except Exception as e:
                    logger.debug(f"No se pudo seleccionar por valor: {e}")
            
            # Si los métodos anteriores fallan, intentar con JavaScript directo
            try:
                # Método 1: Usar la propiedad value
                js_script = f"document.getElementById('{select_id}').value = '{bien_value}';"
                js_script += f"var evt = document.createEvent('HTMLEvents'); evt.initEvent('change', true, true);"
                js_script += f"document.getElementById('{select_id}').dispatchEvent(evt);"
                self.driver.execute_script(js_script)
                logger.info(f"✅ Seleccionado '{visible_text}' usando JavaScript (value)")
                time.sleep(1)
                return True
            except Exception:
                # Método 2: Seleccionar la opción directamente
                try:
                    js_select_option = f"""
                    var select = document.getElementById('{select_id}');
                    for(var i=0; i<select.options.length; i++) {{
                        if(select.options[i].text === '{visible_text}') {{
                            select.selectedIndex = i;
                            select.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            break;
                        }}
                    }}
                    """
                    self.driver.execute_script(js_select_option)
                    logger.info(f"✅ Seleccionado '{visible_text}' usando JavaScript (selectedIndex)")
                    time.sleep(1)
                    return True
                except Exception as e:
                    logger.debug(f"No se pudo seleccionar con JavaScript: {e}")
        except Exception as e:
            logger.debug(f"Error con ID exacto: {e}")
        
        # 2. Métodos alternativos con otros selectores si el ID exacto falla
        select_candidates = [
            # Otros posibles selectores basados en el HTML proporcionado
            (By.NAME, "frmVisualizarRepresentantesPostor:j_id294"),
            (By.CSS_SELECTOR, "select.iceSelOneMnu"),
            (By.XPATH, "//select[contains(@id, 'frmVisualizarRepresentantesPostor')]"),
            (By.XPATH, "//select[contains(@class, 'iceSelOneMnu')]"),
            (By.XPATH, "//td[contains(text(), 'Objeto de la Contratación')]/following::select[1]"),
            (By.XPATH, "//select[contains(@onchange, 'iceSubmitPartial')]"),
            (By.XPATH, "//option[text()='Bien']/parent::select"),
        ]
        
        # Intentar selección con selectores alternativos
        for by, val in select_candidates:
            try:
                sel_el = WebDriverWait(self.driver, 4).until(EC.presence_of_element_located((by, val)))
                try:
                    select = Select(sel_el)
                    select.select_by_visible_text(visible_text)
                    logger.info(f"✅ Seleccionado '{visible_text}' con selector alternativo {by}={val}")
                    time.sleep(1)
                    return True
                except Exception:
                    try:
                        # Intentar seleccionar por valor
                        select.select_by_value(bien_value)
                        logger.info(f"✅ Seleccionado '{visible_text}' usando valor {bien_value} con selector {by}={val}")
                        time.sleep(1)
                        return True
                    except Exception:
                        # Intentar click directo en la opción
                        options = sel_el.find_elements(By.TAG_NAME, "option")
                        for opt in options:
                            if opt.text.strip() == visible_text:
                                opt.click()
                                logger.info(f"✅ Seleccionado '{visible_text}' con click directo")
                                time.sleep(1)
                                return True
            except Exception:
                continue
        
        # 3. Último recurso: buscar cualquier select y probar con cada uno
        try:
            logger.info("Intentando último recurso con todos los selects...")
            all_selects = self.driver.find_elements(By.TAG_NAME, "select")
            for select_el in all_selects:
                try:
                    options = select_el.find_elements(By.TAG_NAME, "option")
                    for option in options:
                        if option.text.strip() == visible_text:
                            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", option)
                            time.sleep(0.5)
                            option.click()
                            logger.info(f"✅ Seleccionado '{visible_text}' con último recurso")
                            time.sleep(1)
                            return True
                except Exception:
                    continue
        except Exception as e:
            logger.warning(f"Falló último recurso: {e}")
        
        logger.error(f"❌ No se pudo seleccionar '{visible_text}' con ningún método")
        return False
    
    def _click_buscar(self):
        """Click en Buscar (varios fallbacks).
        
        Returns:
            bool: True si se hizo click correctamente, False si falló
        """
        buscar_candidates = [
            (By.XPATH, "//input[@value='Buscar']"),
            (By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'buscar')]"),
            (By.NAME, "btnBuscar"),
            (By.ID, "btnBuscar"),
        ]
        for by, val in buscar_candidates:
            try:
                return self.wait_click((by, val), timeout=6)
            except Exception:
                continue
        return False
    
    def procesar_listado(self, max_paginas=109, max_por_pagina=10):
        """Procesa el listado de resultados, página por página.
        
        Args:
            max_paginas (int): Número máximo de páginas a procesar (por defecto 109)
            max_por_pagina (int): Número máximo de filas por página
            
        Returns:
            int: Número total de procedimientos procesados
        """
        logger.info(f"Procesando listado (máx. {max_paginas} páginas, {max_por_pagina} por página)")
        pagina_actual = 1
        total_procesados = 0
        
        while pagina_actual <= max_paginas:
            logger.info(f"Procesando página {pagina_actual} de {max_paginas}...")
            
            # Bandera para controlar si hemos completado todos los items de la página actual
            pagina_completada = False
            filas_procesadas_en_pagina = 0
            
            while not pagina_completada:
                # Obtener filas frescas cada vez (evita elementos obsoletos)
                filas = self._encontrar_filas_listado()
                if not filas:
                    logger.warning(f"No se encontraron filas en la página {pagina_actual}")
                    pagina_completada = True
                    break
                
                # Número de filas a procesar en esta página
                num_filas = min(len(filas), max_por_pagina)
                filas_restantes = num_filas - filas_procesadas_en_pagina
                
                if filas_restantes <= 0:
                    # Ya hemos procesado todas las filas de esta página
                    logger.info(f"Todas las filas ({num_filas}) de la página {pagina_actual} han sido procesadas")
                    pagina_completada = True
                    break
                
                logger.info(f"Encontradas {num_filas} filas, procesadas {filas_procesadas_en_pagina}, restantes {filas_restantes}")
                
                # Procesar solo la siguiente fila sin procesar
                i = filas_procesadas_en_pagina + 1  # índice visual (1-based)
                indice_fila = filas_procesadas_en_pagina  # índice real (0-based)
                
                if indice_fila >= len(filas):
                    logger.warning(f"Índice de fila {indice_fila} fuera de rango. Total filas: {len(filas)}")
                    pagina_completada = True
                    break
                
                fila = filas[indice_fila]
                
                try:
                    logger.info(f"Procesando fila {i}/{num_filas} en página {pagina_actual}...")
                    
                    # Abrir detalle de la fila
                    if self._abrir_detalle_de_fila(fila):
                        # Descargar adjuntos
                        num_descargados = self._descargar_adjuntos_en_detalle()
                        logger.info(f"Descargados {num_descargados} adjuntos")
                        
                        # Volver al listado
                        if not self._volver_al_listado():
                            logger.error("No se pudo volver al listado. Reiniciando flujo...")
                            # Intentar navegar nuevamente a la búsqueda
                            self.navegar_a_busqueda()
                            self.seleccionar_objeto_y_buscar("Bien")
                            # Reiniciar el conteo para esta página ya que estamos volviendo a cargarla
                            filas_procesadas_en_pagina = 0
                            continue
                    else:
                        logger.warning(f"No se pudo abrir el detalle de la fila {i}")
                    
                    # Marcar esta fila como procesada y continuar con la siguiente
                    filas_procesadas_en_pagina += 1
                    total_procesados += 1
                    
                    # Verificar si hemos terminado todas las filas de esta página
                    if filas_procesadas_en_pagina >= num_filas:
                        logger.info(f"Completadas todas las filas ({num_filas}) de la página {pagina_actual}")
                        pagina_completada = True
                        break
                    
                except Exception as e:
                    logger.error(f"Error procesando fila {i}: {e}")
                    traceback.print_exc()
                    # Intentar continuar con la siguiente fila
                    try:
                        self._volver_al_listado()
                        # Incrementamos el contador ya que pasamos a la siguiente
                        filas_procesadas_en_pagina += 1
                    except:
                        # Si no podemos volver, reiniciar flujo pero mantenemos la página actual
                        self.navegar_a_busqueda()
                        self.seleccionar_objeto_y_buscar("Bien")
                        # Reiniciamos el conteo ya que estamos recargando la página
                        filas_procesadas_en_pagina = 0
            
            # Solo cuando hayamos completado todas las filas de la página, ir a la siguiente
            if pagina_completada:
                logger.info(f"Página {pagina_actual} completada. Avanzando a siguiente página...")
                if not self._ir_a_siguiente_pagina():
                    logger.info("No hay más páginas o no se pudo avanzar")
                    break
                
                pagina_actual += 1
                # Esperar a que cargue la nueva página
                time.sleep(2)
            
        logger.info(f"Procesamiento del listado completado. Total procesados: {total_procesados}")
        return total_procesados
    
    def _encontrar_filas_listado(self):
        """Encuentra las filas del listado de resultados.
        
        Returns:
            list: Lista de elementos WebElement que representan las filas
        """
        # Intentar diferentes estrategias para encontrar la tabla y sus filas
        table_candidates = [
            "//table[contains(@class,'lista')]/tbody/tr[not(contains(@class,'header'))]",
            "//table[contains(@class,'iceDatTbl')]/tbody/tr[not(contains(@class,'header'))]",
            "//table[@id='resultados']/tbody/tr[not(contains(@class,'header'))]",
            "//table[contains(@class,'lista') or contains(@class,'iceDatTbl') or @id='resultados']/tbody/tr"
        ]
        
        for xpath in table_candidates:
            try:
                # Esperar a que al menos una fila esté presente
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, xpath))
                )
                filas = self.driver.find_elements(By.XPATH, xpath)
                # Filtrar filas que parecen ser de encabezado o vacías
                filas = [f for f in filas if len(f.find_elements(By.TAG_NAME, "td")) > 1]
                if filas:
                    return filas
            except Exception as e:
                logger.debug(f"No se encontraron filas con {xpath}: {e}")
        
        return []
    
    def _abrir_detalle_de_fila(self, tr):
        """Abre el detalle de una fila del listado usando el botón 'Ficha de Selección' en la columna 'Acciones'.
        
        Args:
            tr: Elemento WebElement que representa la fila
            
        Returns:
            bool: True si se abrió correctamente, False si falló
        """
        try:
            # Estrategia 1 (específica para el botón Ficha de Selección en Acciones)
            try:
                # Buscar específicamente el botón de imagen "Ficha de Selección" según info del usuario
                ficha_buttons = tr.find_elements(By.XPATH, 
                    ".//input[contains(@class, 'btnVisualizarFichaSeleccion') or @title='Ficha de Selección' or contains(@src, 'fichaSeleccion.gif')]")
                
                if ficha_buttons:
                    ficha_button = ficha_buttons[0]
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", ficha_button)
                    time.sleep(0.3)
                    self.driver.execute_script("arguments[0].click();", ficha_button)
                    logger.info("✅ Detalle abierto usando botón Ficha de Selección")
                    time.sleep(2)
                    return True
                
                # Buscar la celda de acciones (última celda de la fila)
                celdas = tr.find_elements(By.TAG_NAME, "td")
                if celdas:
                    # La columna de acciones es la última columna
                    celda_acciones = celdas[-1]
                    
                    # Buscar botones de imagen en la celda de acciones
                    img_buttons = celda_acciones.find_elements(By.TAG_NAME, "input")
                    for btn in img_buttons:
                        if btn.get_attribute("type") == "image":
                            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                            time.sleep(0.3)
                            self.driver.execute_script("arguments[0].click();", btn)
                            logger.info("✅ Detalle abierto usando botón de imagen en Acciones")
                            time.sleep(2)
                            return True
                    
                    # Buscar enlaces o íconos si no hay botones de imagen
                    enlaces = celda_acciones.find_elements(By.TAG_NAME, "a")
                    if enlaces:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", enlaces[0])
                        time.sleep(0.3)
                        enlaces[0].click()
                        logger.info("✅ Detalle abierto usando enlace en columna Acciones")
                        time.sleep(2)
                        return True
                    
                    # Si no hay enlaces directos, buscar íconos
                    iconos = celda_acciones.find_elements(By.TAG_NAME, "img")
                    if iconos:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", iconos[0])
                        time.sleep(0.3)
                        iconos[0].click()
                        logger.info("✅ Detalle abierto usando ícono en columna Acciones")
                        time.sleep(2)
                        return True
            except Exception as e:
                logger.debug(f"No se encontró botón Ficha de Selección: {e}")
            
            # Estrategia 2: Buscar enlaces con textos comunes de detalle
            for texto in ["Ver", "Detalle", "Detalles", "Ficha"]:
                try:
                    links = tr.find_elements(By.XPATH, f".//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), '{texto.lower()}')]")
                    if links:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", links[0])
                        time.sleep(0.3)
                        links[0].click()
                        logger.info(f"✅ Detalle abierto usando enlace '{texto}'")
                        time.sleep(2)
                        return True
                except Exception:
                    pass
            
            # Estrategia 3: Buscar iconos (imágenes) que pueden ser enlaces de detalle
            try:
                iconos = tr.find_elements(By.XPATH, ".//img[contains(@src, 'ver') or contains(@src, 'detail') or contains(@src, 'lupa')]")
                if iconos:
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", iconos[0])
                    time.sleep(0.3)
                    iconos[0].click()
                    logger.info("✅ Detalle abierto usando ícono")
                    time.sleep(2)
                    return True
            except Exception:
                pass
            
            # Estrategia 4: Probar con el primer enlace de la fila
            try:
                links = tr.find_elements(By.TAG_NAME, "a")
                if links:
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", links[0])
                    time.sleep(0.3)
                    links[0].click()
                    logger.info("✅ Detalle abierto usando primer enlace de la fila")
                    time.sleep(2)
                    return True
            except Exception:
                pass
            
            logger.warning("No se encontró enlace de detalle en la fila")
            return False
            
        except StaleElementReferenceException:
            logger.warning("Elemento obsoleto al intentar abrir detalle")
            return False
        except Exception as e:
            logger.error(f"Error al abrir detalle: {e}")
            return False
    
    def _descargar_adjuntos_en_detalle(self):
        """Descarga los adjuntos disponibles en la página de detalle (TDR, bases administrativas, etc).
        
        Returns:
            int: Número de adjuntos descargados
        """
        # Contar archivos antes para comparar después
        archivos_antes = set(os.listdir(self.download_path))
        total_descargados = 0
        
        # Estrategia 1 (PRIORITARIA): Buscar documentos en la sección "Ver documentos por Etapa"
        logger.info("Buscando documentos en sección 'Ver documentos por Etapa'...")
        
        try:
            # Primero expandir la sección si está colapsada
            try:
                # Buscar el encabezado "Ver documentos por Etapa"
                etapa_header = self.driver.find_elements(By.XPATH, 
                    "//td[contains(text(), 'Ver documentos por Etapa')] | //legend[contains(text(), 'Ver documentos por Etapa')]")
                
                if etapa_header:
                    # Hacer clic para expandir si es necesario
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", etapa_header[0])
                    etapa_header[0].click()
                    time.sleep(1)
                    logger.info("Sección 'Ver documentos por Etapa' expandida")
            except Exception as e:
                logger.debug(f"No se pudo expandir la sección: {e}")
            
            # Ahora buscar la tabla dentro de la sección
            filas_documentos = self.driver.find_elements(By.XPATH, 
                "//legend[contains(text(), 'Ver documentos por Etapa')]/following::table[1]//tr | " +
                "//td[contains(text(), 'Ver documentos por Etapa')]/following::table[1]//tr")
            
            if not filas_documentos:
                # Si no encontramos la tabla con ese selector, intentar encontrarla por su estructura
                filas_documentos = self.driver.find_elements(By.XPATH,
                    "//table[.//th[contains(text(), 'Documento') or contains(text(), 'Archivo')]]//tr[position()>1]")
            
            if filas_documentos:
                # Filtrar filas que no parecen ser de encabezado
                filas_documentos = [f for f in filas_documentos if len(f.find_elements(By.TAG_NAME, "td")) > 1]
                logger.info(f"Encontradas {len(filas_documentos)} filas de documentos en la tabla")
                
                # Procesar cada fila de la tabla de documentos SECUENCIALMENTE
                for idx, fila in enumerate(filas_documentos, 1):
                    # Archivos antes de esta fila específica
                    archivos_antes_fila = set(os.listdir(self.download_path))
                    
                    try:
                        # Intentar obtener información del documento
                        nombre_doc = "Documento"
                        try:
                            # Intentar obtener el nombre del documento de la columna correspondiente
                            celdas = fila.find_elements(By.TAG_NAME, "td")
                            if len(celdas) >= 3:  # Asumiendo formato: Nro, Etapa, Documento, Archivo, Fecha
                                if len(celdas) >= 5:  # Formato completo
                                    nombre_doc = celdas[2].text.strip() or f"Documento {idx}"
                                else:
                                    nombre_doc = celdas[1].text.strip() or f"Documento {idx}"
                        except Exception:
                            nombre_doc = f"Documento {idx}"
                        
                        # Información para logging
                        tipo_archivo = "Desconocido"
                        tamaño = ""
                        
                        # Buscar elementos descargables en esta fila
                        enlaces_fila = []
                        
                        # 1. Buscar imágenes específicas que indican tipo de archivo
                        # - PDF
                        pdf_elements = fila.find_elements(By.XPATH, ".//img[contains(@src, 'pdf')]")
                        if pdf_elements:
                            tipo_archivo = "PDF"
                            # Buscar el enlace padre de la imagen
                            for pdf_img in pdf_elements:
                                try:
                                    parent = pdf_img.find_element(By.XPATH, "..")
                                    if parent.tag_name.lower() == "a":
                                        enlaces_fila.append(parent)
                                except Exception:
                                    pass
                        
                        # - WinRAR/ZIP (prioritario según feedback del usuario)
                        # Primero intentamos buscar estos archivos ya que son prioritarios
                        rar_elements = fila.find_elements(By.XPATH, 
                            ".//img[contains(@src, 'rar') or contains(@src, 'winrar') or contains(@src, 'zip')]")
                        if rar_elements:
                            tipo_archivo = "RAR/ZIP"
                            # Buscar el enlace padre de la imagen
                            for rar_img in rar_elements:
                                try:
                                    parent = rar_img.find_element(By.XPATH, "..")
                                    if parent.tag_name.lower() == "a":
                                        enlaces_fila.append(parent)
                                except Exception:
                                    # Intentar encontrar enlaces cercanos si el padre no es un enlace
                                    try:
                                        nearest_a = fila.find_element(By.XPATH, 
                                            ".//*[contains(@class, 'tamanioarchivo') or text()[contains(., 'KB')]]//ancestor::td//a")
                                        enlaces_fila.append(nearest_a)
                                        logger.info("Encontrado enlace cercano a tamaño de archivo")
                                    except Exception:
                                        pass
                            
                            # Buscar también por span de tamaño que contiene 'KB'
                            try:
                                size_spans = fila.find_elements(By.XPATH, 
                                    ".//*[contains(text(), 'KB') or @id[contains(., 'KB')]]")
                                for span in size_spans:
                                    try:
                                        # Buscar enlace en la misma celda o celda vecina
                                        parent_td = span.find_element(By.XPATH, "./ancestor::td")
                                        a_elements = parent_td.find_elements(By.TAG_NAME, "a")
                                        enlaces_fila.extend(a_elements)
                                        logger.info(f"Encontrados {len(a_elements)} enlaces cerca del tamaño en KB")
                                    except Exception:
                                        pass
                            except Exception:
                                pass
                        
                        # - DOC/DOCX
                        if not enlaces_fila:
                            doc_elements = fila.find_elements(By.XPATH, ".//img[contains(@src, 'doc') or contains(@src, 'word')]")
                            if doc_elements:
                                tipo_archivo = "DOC/DOCX"
                                # Buscar el enlace padre de la imagen
                                for doc_img in doc_elements:
                                    try:
                                        parent = doc_img.find_element(By.XPATH, "..")
                                        if parent.tag_name.lower() == "a":
                                            enlaces_fila.append(parent)
                                    except Exception:
                                        pass
                        
                        # Si no encontramos por imágenes, buscar cualquier enlace en la fila
                        if not enlaces_fila:
                            enlaces = fila.find_elements(By.TAG_NAME, "a")
                            enlaces_fila.extend(enlaces)
                        
                        # Si no hay enlaces, intentar buscar imágenes que puedan ser clicables
                        if not enlaces_fila:
                            img_elements = fila.find_elements(By.TAG_NAME, "img")
                            for img in img_elements:
                                try:
                                    parent = img.find_element(By.XPATH, "..")
                                    if parent.tag_name.lower() == "a":
                                        enlaces_fila.append(parent)
                                except Exception:
                                    pass
                        
                        # Intentar obtener el tamaño del archivo si está disponible
                        try:
                            # El tamaño suele estar entre paréntesis, por ejemplo (1164343 KB)
                            texto_fila = fila.text
                            import re
                            kb_match = re.search(r'\((\d+)\s*KB\)', texto_fila)
                            if kb_match:
                                tamaño = f" ({kb_match.group(1)} KB)"
                        except Exception:
                            pass
                        
                        # Descargar secuencialmente cada elemento encontrado en esta fila
                        for elemento in enlaces_fila:
                            try:
                                logger.info(f"Descargando {tipo_archivo}: '{nombre_doc}'{tamaño}...")
                                
                                # Scroll y click
                                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", elemento)
                                time.sleep(1)  # Esperar un poco más para asegurar que el elemento es visible
                                
                                # Verificar número de archivos antes de descargar
                                archivos_antes_click = set(os.listdir(self.download_path))
                                
                                # Intentar click directo primero
                                try:
                                    elemento.click()
                                    logger.info("Click directo realizado")
                                except Exception as e:
                                    logger.debug(f"Click directo falló: {e}, intentando con JavaScript")
                                    # Si falla, usar JavaScript
                                    self.driver.execute_script("arguments[0].click();", elemento)
                                    logger.info("Click con JavaScript realizado")
                                
                                # Esperar a que inicie la descarga y se complete
                                logger.info("Esperando a que se complete la descarga...")
                                time.sleep(3)  # Esperar a que inicie la descarga
                                
                                # Esperar específicamente a que este archivo termine de descargarse
                                self._esperar_descargas_completas()
                                
                                # Verificar si se descargó un nuevo archivo
                                archivos_despues_click = set(os.listdir(self.download_path))
                                nuevos_archivos_click = archivos_despues_click - archivos_antes_click
                                
                                if nuevos_archivos_click:
                                    logger.info(f"✅ Descargado correctamente {len(nuevos_archivos_click)} archivo(s)")
                                    total_descargados += len(nuevos_archivos_click)
                                    # Solo necesitamos un archivo por fila, así que podemos continuar con la siguiente
                                    break
                                else:
                                    logger.warning("⚠️ No se detectaron nuevos archivos, reintentando...")
                                    # Intentar una vez más con JavaScript directo
                                    try:
                                        self.driver.execute_script("""
                                            arguments[0].dispatchEvent(new MouseEvent('click', {
                                                bubbles: true,
                                                cancelable: true,
                                                view: window
                                            }));
                                        """, elemento)
                                        time.sleep(3)
                                        self._esperar_descargas_completas()
                                    except Exception:
                                        pass
                            except Exception as e:
                                logger.error(f"Error descargando elemento: {e}")
                        
                        # Verificar si se descargó algún archivo de esta fila
                        archivos_despues_fila = set(os.listdir(self.download_path))
                        nuevos_archivos_fila = archivos_despues_fila - archivos_antes_fila
                        
                        if nuevos_archivos_fila:
                            logger.info(f"✅ Fila {idx}: Se descargó correctamente '{nombre_doc}'")
                        else:
                            logger.warning(f"⚠️ Fila {idx}: No se pudo descargar '{nombre_doc}'")
                            
                    except Exception as e:
                        logger.error(f"Error procesando fila {idx}: {e}")
                
                # Verificar cuántos archivos se descargaron en total
                archivos_despues = set(os.listdir(self.download_path))
                nuevos_archivos = archivos_despues - archivos_antes
                
                if nuevos_archivos:
                    logger.info(f"✅ Descargados {len(nuevos_archivos)} archivos en total de la sección 'Ver documentos por Etapa'")
                    return len(nuevos_archivos)
                else:
                    logger.warning("No se pudieron descargar archivos de la sección 'Ver documentos por Etapa'")
            else:
                logger.debug("No se encontró la tabla de documentos por etapa")
                
        except Exception as e:
            logger.error(f"Error procesando sección 'Ver documentos por Etapa': {e}")
        
        # Si la estrategia 1 falló, intentar con estrategias alternativas
        logger.info("Buscando documentos con estrategias alternativas...")
        enlaces_descarga = []
        
        # Estrategia 2: Enlaces con textos relacionados a TDR y Bases
        tdr_keywords = [
            "tdr", "términos de referencia", "terminos de referencia", 
            "bases", "base", "administrativas", "integradas", 
            "técnicas", "tecnicas", "especificaciones"
        ]
        
        for keyword in tdr_keywords:
            try:
                tdr_links = self.driver.find_elements(By.XPATH, 
                    f"//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), '{keyword}')]")
                enlaces_descarga.extend(tdr_links)
            except Exception:
                pass
        
        # Estrategia 3: Enlaces con texto "Descargar"
        try:
            descargar_links = self.driver.find_elements(By.XPATH, 
                "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'descargar')]")
            enlaces_descarga.extend(descargar_links)
        except Exception:
            pass
        
        # Estrategia 4: Enlaces con extensiones comunes
        extensiones = ["pdf", "zip", "rar", "doc", "docx", "xls", "xlsx"]
        for ext in extensiones:
            try:
                ext_links = self.driver.find_elements(By.XPATH, 
                    f"//a[contains(translate(@href, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '.{ext}')]")
                enlaces_descarga.extend(ext_links)
            except Exception:
                pass
        
        # Estrategia 5: Buscar imágenes PDF/DOC
        try:
            img_pdf_links = self.driver.find_elements(By.XPATH, 
                "//img[contains(@src, 'pdf') or contains(@src, 'doc')]/parent::a")
            enlaces_descarga.extend(img_pdf_links)
        except Exception:
            pass
        
        # Estrategia 6: Buscar en tablas genéricas
        try:
            filas_documentos = self.driver.find_elements(By.XPATH, 
                "//table[contains(@class, 'iceDatTbl') or contains(@class, 'lista')]/tbody/tr")
            
            for fila in filas_documentos:
                try:
                    # Buscar enlaces en las filas
                    enlaces = fila.find_elements(By.TAG_NAME, "a")
                    enlaces_descarga.extend(enlaces)
                except Exception:
                    pass
        except Exception:
            pass
        
        # Eliminar duplicados
        enlaces_unicos = []
        hrefs_vistos = set()
        for enlace in enlaces_descarga:
            try:
                href = enlace.get_attribute('href')
                if href and href not in hrefs_vistos:
                    hrefs_vistos.add(href)
                    enlaces_unicos.append(enlace)
            except Exception:
                pass
        
        # Descargar cada adjunto
        num_descargados = 0
        for i, enlace in enumerate(enlaces_unicos, 1):
            try:
                # Obtener texto o nombre del enlace para logging
                try:
                    texto_enlace = enlace.text.strip() or enlace.get_attribute('title') or f"Adjunto {i}"
                except:
                    texto_enlace = f"Adjunto {i}"
                
                logger.info(f"Descargando {texto_enlace}...")
                
                # Scroll y click
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", enlace)
                time.sleep(0.5)
                
                # Intentar click directo primero
                try:
                    enlace.click()
                except Exception:
                    # Si falla, usar JavaScript
                    self.driver.execute_script("arguments[0].click();", enlace)
                
                # Esperar a que inicie la descarga
                time.sleep(2)
                num_descargados += 1
                
            except Exception as e:
                logger.error(f"Error descargando adjunto {i}: {e}")
        
        # Esperar a que todas las descargas terminen
        self._esperar_descargas_completas()
        
        # Contar archivos después para verificar cuántos se descargaron realmente
        archivos_despues = set(os.listdir(self.download_path))
        nuevos_archivos = archivos_despues - archivos_antes
        
        logger.info(f"Descargados {len(nuevos_archivos)} archivos en total")
        return len(nuevos_archivos)
    
    def _esperar_descargas_completas(self, timeout=60):
        """Espera a que todas las descargas en progreso (.crdownload) terminen.
        
        Args:
            timeout (int): Tiempo máximo de espera en segundos
            
        Returns:
            bool: True si todas las descargas terminaron, False si se alcanzó el timeout
        """
        logger.info("Esperando a que las descargas terminen...")
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            # Buscar archivos .crdownload en el directorio de descargas
            crdownload_files = glob.glob(os.path.join(self.download_path, "*.crdownload"))
            if not crdownload_files:
                logger.info("Todas las descargas completadas")
                return True
            
            # Esperar y verificar de nuevo
            logger.debug(f"Esperando {len(crdownload_files)} descargas en progreso...")
            time.sleep(2)
        
        logger.warning(f"Timeout de {timeout}s alcanzado esperando descargas")
        return False
    
    def _volver_al_listado(self):
        """Vuelve al listado desde la página de detalle.
        
        Returns:
            bool: True si se volvió correctamente, False si falló
        """
        # Estrategias para volver al listado
        volver_selectors = [
            (By.LINK_TEXT, "Volver"),
            (By.LINK_TEXT, "Regresar"),
            (By.XPATH, "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'volver')]"),
            (By.XPATH, "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'regresar')]"),
            (By.XPATH, "//input[@value='Volver']"),
            (By.XPATH, "//input[@value='Regresar']"),
            (By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'volver')]"),
            (By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'regresar')]"),
        ]
        
        for by, val in volver_selectors:
            try:
                if self.wait_click((by, val), timeout=5):
                    time.sleep(2)  # Esperar a que cargue el listado
                    return True
            except Exception:
                continue
        
        return False
    
    def _ir_a_siguiente_pagina(self):
        """Navega a la siguiente página de resultados.
        
        Returns:
            bool: True si se navegó correctamente, False si no hay más páginas o falló
        """
        # 1. Estrategia para paginación numérica (como se ve en la captura)
        try:
            # Buscar números de página en la parte inferior
            pagina_actual_texto = None
            
            # Buscar la página actual basado en clases de estilo
            pagina_activa = self.driver.find_elements(By.XPATH, "//a[contains(@class, 'icePgpLnkActv') or contains(@class, 'active') or contains(@style, 'bold')]")
            if pagina_activa:
                pagina_actual_texto = pagina_activa[0].text.strip()
                
            # Si no encontramos por clase, buscar por número mostrado en algún elemento
            if not pagina_actual_texto:
                # Elementos de información de paginación (ej: "Página 1 de 109")
                info_pagina = self.driver.find_elements(By.XPATH, "//span[contains(., 'Página') or contains(., 'Page')]")
                if info_pagina:
                    texto_info = info_pagina[0].text
                    import re
                    match = re.search(r'Página\s+(\d+)\s+de\s+(\d+)', texto_info)
                    if match:
                        pagina_actual_texto = match.group(1)
                        total_paginas = match.group(2)
                        logger.info(f"Información de paginación: Página {pagina_actual_texto} de {total_paginas}")
            
            # Si tenemos el número de página actual, buscar el siguiente
            if pagina_actual_texto and pagina_actual_texto.isdigit():
                pagina_actual_num = int(pagina_actual_texto)
                siguiente_num = pagina_actual_num + 1
                
                # Intentar hacer clic en el enlace con el número de la siguiente página
                enlaces_numero = self.driver.find_elements(By.XPATH, f"//a[text()='{siguiente_num}' or contains(., '{siguiente_num}')]")
                if enlaces_numero:
                    enlace = enlaces_numero[0]
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", enlace)
                    time.sleep(0.3)
                    enlace.click()
                    logger.info(f"Navegando a la página {siguiente_num} usando link numérico")
                    time.sleep(2)
                    return True
                
                # Si no encontramos el número directamente, buscar botones de navegación
                enlaces_numericos = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'icePnlPgn')]//a | //table[contains(@class, 'icePnlPgn')]//a")
                for enlace in enlaces_numericos:
                    texto = enlace.text.strip()
                    if texto.isdigit() and int(texto) == siguiente_num:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", enlace)
                        time.sleep(0.3)
                        enlace.click()
                        logger.info(f"Navegando a la página {siguiente_num} usando paginador numérico")
                        time.sleep(2)
                        return True
        except Exception as e:
            logger.debug(f"Error en estrategia de paginación numérica: {e}")
        
        # 2. Estrategia para botón "Siguiente"
        siguiente_selectors = [
            (By.LINK_TEXT, "Siguiente"),
            (By.XPATH, "//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÜ','abcdefghijklmnopqrstuvwxyzáéíóúü'), 'siguiente')]"),
            (By.XPATH, "//img[contains(@src, 'next') or contains(@src, 'siguiente')]/parent::a"),
            (By.XPATH, "//a[contains(@href, 'next') or contains(@onclick, 'next')]"),
            (By.XPATH, "//a[contains(@class, 'icePgpLnk') and text()='Siguiente']"),
        ]
        
        for by, val in siguiente_selectors:
            try:
                # Verificar primero si el elemento está presente
                if self._element_present(by, val, timeout=5):
                    elemento = self.driver.find_element(by, val)
                    
                    # Verificar si está deshabilitado
                    clases = elemento.get_attribute("class") or ""
                    if "disabled" in clases or "inactive" in clases:
                        logger.info("Botón de siguiente página está deshabilitado")
                        return False
                    
                    # Intentar hacer click
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", elemento)
                    time.sleep(0.5)
                    elemento.click()
                    logger.info("Navegando a la siguiente página usando botón 'Siguiente'")
                    time.sleep(2)  # Esperar a que cargue la siguiente página
                    return True
            except Exception as e:
                logger.debug(f"No se pudo navegar con {by}={val}: {e}")
                continue
        
        # 3. Estrategia para iconos de navegación
        try:
            iconos_siguiente = self.driver.find_elements(By.XPATH, "//img[contains(@src, 'next') or contains(@src, 'arrow') or contains(@src, 'siguiente')]")
            for icono in iconos_siguiente:
                try:
                    # Intentar hacer clic en el icono o su elemento padre si es un enlace
                    padre = icono.find_element(By.XPATH, "..")
                    if padre.tag_name.lower() == "a":
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", padre)
                        time.sleep(0.3)
                        padre.click()
                        logger.info("Navegando a la siguiente página usando icono de navegación")
                        time.sleep(2)
                        return True
                    else:
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", icono)
                        time.sleep(0.3)
                        icono.click()
                        logger.info("Navegando a la siguiente página usando icono directo")
                        time.sleep(2)
                        return True
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Error en estrategia de iconos: {e}")
        
        logger.info("No se encontró botón de siguiente página o no hay más páginas")
        return False
    
    def listar_archivos_descargados(self):
        """Lista los archivos descargados en el directorio de descargas.
        
        Returns:
            list: Lista de rutas de archivos descargados
        """
        logger.info("\nARCHIVOS DESCARGADOS:")
        try:
            # Extensiones relevantes
            extensiones = (".pdf", ".zip", ".rar", ".doc", ".docx", ".xls", ".xlsx")
            
            # Listar archivos
            archivos = []
            for archivo in os.listdir(self.download_path):
                if archivo.lower().endswith(extensiones):
                    ruta = os.path.join(self.download_path, archivo)
                    tam_kb = os.path.getsize(ruta) / 1024
                    fecha = datetime.fromtimestamp(os.path.getmtime(ruta)).strftime('%Y-%m-%d %H:%M:%S')
                    archivos.append((archivo, tam_kb, fecha))
            
            # Ordenar por fecha de modificación (más reciente primero)
            archivos.sort(key=lambda x: x[2], reverse=True)
            
            # Mostrar en el log
            if archivos:
                for i, (archivo, tam_kb, fecha) in enumerate(archivos, 1):
                    logger.info(f"  {i}. {archivo} ({tam_kb:.1f} KB) - {fecha}")
            else:
                logger.warning("  No se encontraron archivos descargados")
            
            return [os.path.join(self.download_path, a[0]) for a in archivos]
            
        except Exception as e:
            logger.error(f"Error listando archivos: {e}")
            return []
    
    def ejecutar_descarga_completa(self):
        """Ejecuta el proceso completo de descarga.
        
        Returns:
            bool: True si el proceso fue exitoso, False si hubo errores
        """
        logger.info("INICIANDO DESCARGA AUTOMÁTICA DEL SEACE")
        logger.info("=" * 60)
        
        try:
            # 1. Login y aceptar políticas
            if not self.login_seace():
                logger.error("Fallo en login, abortando...")
                return False
            
            # 2. Navegar a búsqueda
            if not self.navegar_a_busqueda():
                logger.error("Fallo en navegación, abortando...")
                return False
            
            # 3. Seleccionar objeto y buscar
            if not self.seleccionar_objeto_y_buscar("Bien"):
                logger.error("Fallo en selección de objeto, abortando...")
                return False
            
            # 4. Procesar listado de resultados
            total_procesados = self.procesar_listado()
            
            # 5. Listar archivos descargados
            self.listar_archivos_descargados()
            
            logger.info("=" * 60)
            logger.info(f"PROCESO COMPLETADO - {total_procesados} procedimientos procesados")
            logger.info(f"Archivos descargados en: {self.download_path}")
            logger.info("=" * 60)
            
            return True
            
        except Exception as e:
            logger.error(f"Error en proceso completo: {e}")
            traceback.print_exc()
            return False
            
        finally:
            logger.info("Cerrando navegador...")
            time.sleep(2)
            try:
                self.driver.quit()
            except Exception:
                pass


def main():
    """Función principal que ejecuta la automatización completa."""
    logger.info("SEACE AUTO DOWNLOADER")
    logger.info("Descarga automática de adjuntos de procedimientos")
    logger.info("=" * 60)
    
    try:
        # Configurar directorio de descargas
        fecha_hoy = datetime.now().strftime("%Y%m%d_%H%M%S")
        download_dir = f"./descargas_seace/bien_{fecha_hoy}"
        
        # Iniciar el proceso directamente
        downloader = SEACEAutoDownloader(download_path=download_dir)
        exito = downloader.ejecutar_descarga_completa()
        
        if exito:
            logger.info("\n✅ PROCESO EXITOSO")
        else:
            logger.error("\n❌ PROCESO CON ERRORES")
        
        return exito
        
    except Exception as e:
        logger.error(f"Error en ejecución principal: {e}")
        traceback.print_exc()
        return False


if __name__ == "__main__":
    main()