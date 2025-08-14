#!/usr/bin/env python3
"""
Script5 - Extractor de información de archivos SEACE
Extrae información de todos los archivos en descargas_seace y los sistematiza en CSV
"""

import os
import sys
import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import tempfile
import shutil

# Agregar el directorio extractor_tdr al path
sys.path.append(os.path.join(os.path.dirname(__file__), 'extractor_tdr'))

try:
    from extractors.pdf_extractor import extract_text_and_tables as extract_pdf
    from extractors.docx_extractor import extract_text_and_tables as extract_docx
    from extractors.zip_handler import ZipHandler
    from extractors.rules_pe import (
        extract_procedimiento_info, extract_montos, extract_fechas,
        extract_fichas_tecnicas, extract_entidad, find_section_content,
        calculate_confidence_score
    )
    EXTRACTORS_AVAILABLE = True
except ImportError as e:
    print(f"Error importando extractores: {e}")
    EXTRACTORS_AVAILABLE = False

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(f'logs/script5_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class SeaceExtractor:
    """Extractor principal para archivos SEACE"""
    
    def __init__(self, descargas_dir: str, output_csv: str):
        self.descargas_dir = Path(descargas_dir)
        self.output_csv = output_csv
        self.temp_dirs = []
        self.processed_files = []
        self.errors = []
        
    def extract_all_files(self) -> List[Dict[str, Any]]:
        """
        Extrae información de todos los archivos en descargas_seace
        
        Returns:
            Lista de diccionarios con información extraída
        """
        logger.info(f"Iniciando extracción de archivos en: {self.descargas_dir}")
        
        # Primero contar todos los archivos para mostrar progreso
        all_files = [f for f in self.descargas_dir.rglob('*') if f.is_file()]
        total_files = len(all_files)
        
        logger.info(f"Total de archivos encontrados: {total_files}")
        
        all_data = []
        processed_count = 0
        
        # Recorrer todos los archivos recursivamente
        for file_path in all_files:
            processed_count += 1
            
            try:
                logger.info(f"[{processed_count}/{total_files}] Procesando: {file_path.name}")
                
                file_data = self.process_single_file(file_path)
                if file_data:
                    all_data.append(file_data)
                    self.processed_files.append(str(file_path))
                    logger.info(f"[{processed_count}/{total_files}] ✓ Completado: {file_path.name}")
                else:
                    logger.info(f"[{processed_count}/{total_files}] ⚠ Omitido (tipo no soportado): {file_path.name}")
                        
            except Exception as e:
                error_msg = f"Error procesando {file_path}: {e}"
                logger.error(f"[{processed_count}/{total_files}] ✗ Error: {file_path.name} - {e}")
                self.errors.append(error_msg)
            
            # Mostrar progreso cada 10 archivos
            if processed_count % 10 == 0:
                progress_pct = (processed_count / total_files) * 100
                logger.info(f"=== PROGRESO: {processed_count}/{total_files} ({progress_pct:.1f}%) - Exitosos: {len(all_data)}, Errores: {len(self.errors)} ===")
        
        logger.info(f"=== EXTRACCIÓN FINALIZADA ===")
        logger.info(f"Total procesados: {processed_count}/{total_files}")
        logger.info(f"Archivos exitosos: {len(all_data)}")
        logger.info(f"Errores: {len(self.errors)}")
        
        return all_data
    
    def process_single_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """
        Procesa un solo archivo y extrae información
        
        Args:
            file_path: Ruta del archivo
            
        Returns:
            Diccionario con información extraída o None
        """
        file_ext = file_path.suffix.lower()
        
        logger.debug(f"Procesando: {file_path}")
        
        # Información básica del archivo
        base_info = {
            'archivo_ruta': str(file_path),
            'archivo_nombre': file_path.name,
            'archivo_directorio': str(file_path.parent),
            'archivo_extension': file_ext,
            'archivo_tamaño': file_path.stat().st_size if file_path.exists() else 0,
            'fecha_procesamiento': datetime.now().isoformat(),
        }
        
        # Procesar según tipo de archivo
        if file_ext == '.pdf':
            return self.process_pdf(file_path, base_info)
        elif file_ext == '.docx':
            return self.process_docx(file_path, base_info)
        elif file_ext == '.zip':
            return self.process_zip(file_path, base_info)
        else:
            # Archivo no soportado
            logger.debug(f"Tipo de archivo no soportado: {file_ext}")
            return None
    
    def process_pdf(self, file_path: Path, base_info: Dict) -> Dict[str, Any]:
        """Procesa archivo PDF"""
        if not EXTRACTORS_AVAILABLE:
            return {**base_info, 'error': 'Extractores no disponibles'}
        
        try:
            # Extraer texto y tablas
            result = extract_pdf(str(file_path))
            
            # Extraer información específica del texto
            text = result.get('text', '')
            extracted_info = self.extract_licitacion_info(text)
            
            # Combinar información
            return {
                **base_info,
                **extracted_info,
                'texto_extraido': text[:1000] if text else '',  # Primeros 1000 chars
                'metodo_extraccion': result.get('metadata', {}).get('extraction_method', ''),
                'paginas': result.get('metadata', {}).get('pages', 0),
                'tablas_encontradas': result.get('metadata', {}).get('tables_found', 0),
                'uso_ocr': result.get('metadata', {}).get('used_ocr', False),
                'error_extraccion': result.get('metadata', {}).get('error', ''),
            }
            
        except Exception as e:
            logger.error(f"Error procesando PDF {file_path}: {e}")
            return {**base_info, 'error': str(e)}
    
    def process_docx(self, file_path: Path, base_info: Dict) -> Dict[str, Any]:
        """Procesa archivo DOCX"""
        if not EXTRACTORS_AVAILABLE:
            return {**base_info, 'error': 'Extractores no disponibles'}
        
        try:
            # Extraer texto y tablas
            result = extract_docx(str(file_path))
            
            # Extraer información específica del texto
            text = result.get('text', '')
            extracted_info = self.extract_licitacion_info(text)
            
            # Combinar información
            return {
                **base_info,
                **extracted_info,
                'texto_extraido': text[:1000] if text else '',  # Primeros 1000 chars
                'metodo_extraccion': 'docx',
                'parrafos': result.get('metadata', {}).get('paragraphs', 0),
                'tablas_encontradas': result.get('metadata', {}).get('tables_found', 0),
                'titulo_documento': result.get('metadata', {}).get('title', ''),
                'autor_documento': result.get('metadata', {}).get('author', ''),
                'error_extraccion': result.get('metadata', {}).get('error', ''),
            }
            
        except Exception as e:
            logger.error(f"Error procesando DOCX {file_path}: {e}")
            return {**base_info, 'error': str(e)}
    
    def process_zip(self, file_path: Path, base_info: Dict) -> Dict[str, Any]:
        """Procesa archivo ZIP"""
        if not EXTRACTORS_AVAILABLE:
            return {**base_info, 'error': 'Extractores no disponibles'}
        
        try:
            with ZipHandler() as zip_handler:
                # Obtener información del ZIP
                zip_info = zip_handler.get_zip_info(str(file_path))
                
                # Extraer archivos del ZIP
                extracted_files = zip_handler.extract_zip_recursive(str(file_path))
                
                # Procesar archivos extraídos
                zip_content_data = []
                for extracted_file in extracted_files:
                    try:
                        file_data = self.process_single_file(Path(extracted_file))
                        if file_data:
                            zip_content_data.append(file_data)
                    except Exception as e:
                        logger.warning(f"Error procesando archivo extraído {extracted_file}: {e}")
                
                # Combinar información del ZIP
                return {
                    **base_info,
                    'tipo_archivo': 'ZIP',
                    'archivos_en_zip': zip_info.get('total_files', 0),
                    'archivos_pdf_zip': zip_info.get('pdf_files', 0),
                    'archivos_docx_zip': zip_info.get('docx_files', 0),
                    'archivos_zip_anidados': zip_info.get('zip_files', 0),
                    'tamaño_descomprimido': zip_info.get('uncompressed_size', 0),
                    'ratio_compresion': zip_info.get('compression_ratio', 0.0),
                    'archivos_procesados_zip': len(zip_content_data),
                    'contenido_zip': json.dumps(zip_content_data, ensure_ascii=False) if zip_content_data else '',
                    'error_extraccion': zip_info.get('error', ''),
                }
                
        except Exception as e:
            logger.error(f"Error procesando ZIP {file_path}: {e}")
            return {**base_info, 'error': str(e)}
    
    def extract_licitacion_info(self, text: str) -> Dict[str, Any]:
        """
        Extrae información específica de licitaciones del texto
        
        Args:
            text: Texto extraído del documento
            
        Returns:
            Diccionario con información de licitación
        """
        if not text or not EXTRACTORS_AVAILABLE:
            return {}
        
        try:
            # Extraer información usando las reglas específicas
            tipo_proc, numero_proc = extract_procedimiento_info(text)
            montos = extract_montos(text)
            fechas = extract_fechas(text)
            fichas = extract_fichas_tecnicas(text)
            entidad = extract_entidad(text)
            
            # Extraer secciones específicas
            objeto = find_section_content(text, 'objeto_contratacion')
            descripcion = find_section_content(text, 'descripcion')
            especificaciones = find_section_content(text, 'especificaciones')
            requisitos = find_section_content(text, 'requisitos')
            cronograma = find_section_content(text, 'cronograma')
            entrega = find_section_content(text, 'entrega')
            presupuesto = find_section_content(text, 'presupuesto')
            items = find_section_content(text, 'items')
            
            # Preparar datos extraídos
            extracted_data = {
                'tipo_procedimiento': tipo_proc,
                'numero_procedimiento': numero_proc,
                'entidad': entidad,
                'objeto_contratacion': objeto,
                'descripcion': descripcion,
                'especificaciones_tecnicas': especificaciones,
                'requisitos': requisitos,
                'cronograma': cronograma,
                'lugar_plazo_entrega': entrega,
                'presupuesto_referencial': presupuesto,
                'items': items,
                'montos_encontrados': json.dumps(montos, ensure_ascii=False) if montos else '',
                'fechas_encontradas': json.dumps(fechas, ensure_ascii=False) if fechas else '',
                'fichas_tecnicas': json.dumps(fichas, ensure_ascii=False) if fichas else '',
            }
            
            # Calcular score de confianza
            confidence = calculate_confidence_score(extracted_data)
            extracted_data['confidence_score'] = confidence
            
            return extracted_data
            
        except Exception as e:
            logger.error(f"Error extrayendo información de licitación: {e}")
            return {'error_licitacion': str(e)}
    
    def save_to_csv(self, data: List[Dict[str, Any]]) -> None:
        """
        Guarda los datos extraídos en un archivo CSV
        
        Args:
            data: Lista de diccionarios con datos extraídos
        """
        if not data:
            logger.warning("No hay datos para guardar")
            return
        
        # Obtener todas las columnas posibles
        all_columns = set()
        for item in data:
            all_columns.update(item.keys())
        
        # Ordenar columnas para mejor legibilidad
        priority_columns = [
            'archivo_nombre', 'archivo_extension', 'archivo_tamaño',
            'tipo_procedimiento', 'numero_procedimiento', 'entidad',
            'objeto_contratacion', 'descripcion', 'especificaciones_tecnicas',
            'presupuesto_referencial', 'montos_encontrados', 'fechas_encontradas',
            'confidence_score', 'metodo_extraccion', 'fecha_procesamiento'
        ]
        
        # Columnas ordenadas: primero las prioritarias, luego el resto
        ordered_columns = []
        for col in priority_columns:
            if col in all_columns:
                ordered_columns.append(col)
                all_columns.remove(col)
        
        # Agregar columnas restantes ordenadas alfabéticamente
        ordered_columns.extend(sorted(all_columns))
        
        # Escribir CSV
        try:
            with open(self.output_csv, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=ordered_columns)
                writer.writeheader()
                
                for item in data:
                    # Limpiar datos para CSV (truncar textos largos)
                    clean_item = {}
                    for key, value in item.items():
                        if isinstance(value, str) and len(value) > 500:
                            # Truncar textos muy largos para mantener CSV ligero
                            clean_item[key] = value[:500] + '...'
                        else:
                            clean_item[key] = value
                    
                    writer.writerow(clean_item)
            
            logger.info(f"Datos guardados en: {self.output_csv}")
            logger.info(f"Registros: {len(data)}, Columnas: {len(ordered_columns)}")
            
        except Exception as e:
            logger.error(f"Error guardando CSV: {e}")
    
    def generate_summary_report(self, data: List[Dict[str, Any]]) -> None:
        """
        Genera un reporte resumen de la extracción
        
        Args:
            data: Lista de diccionarios con datos extraídos
        """
        summary = {
            'total_archivos_procesados': len(data),
            'total_errores': len(self.errors),
            'archivos_por_extension': {},
            'tipos_procedimiento': {},
            'entidades_encontradas': set(),
            'archivos_con_alta_confianza': 0,
            'archivos_con_texto_extraido': 0,
        }
        
        for item in data:
            # Contar por extensión
            ext = item.get('archivo_extension', 'unknown')
            summary['archivos_por_extension'][ext] = summary['archivos_por_extension'].get(ext, 0) + 1
            
            # Contar tipos de procedimiento
            tipo = item.get('tipo_procedimiento')
            if tipo:
                summary['tipos_procedimiento'][tipo] = summary['tipos_procedimiento'].get(tipo, 0) + 1
            
            # Recopilar entidades
            entidad = item.get('entidad')
            if entidad:
                summary['entidades_encontradas'].add(entidad)
            
            # Contar archivos con alta confianza
            confidence = item.get('confidence_score', 0)
            if confidence > 0.7:
                summary['archivos_con_alta_confianza'] += 1
            
            # Contar archivos con texto extraído
            if item.get('texto_extraido'):
                summary['archivos_con_texto_extraido'] += 1
        
        # Convertir set a lista para JSON
        summary['entidades_encontradas'] = list(summary['entidades_encontradas'])
        
        # Guardar reporte
        report_file = self.output_csv.replace('.csv', '_resumen.json')
        try:
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Reporte resumen guardado en: {report_file}")
            
            # Log del resumen
            logger.info("=== RESUMEN DE EXTRACCIÓN ===")
            logger.info(f"Archivos procesados: {summary['total_archivos_procesados']}")
            logger.info(f"Errores: {summary['total_errores']}")
            logger.info(f"Archivos por extensión: {summary['archivos_por_extension']}")
            logger.info(f"Tipos de procedimiento: {summary['tipos_procedimiento']}")
            logger.info(f"Entidades únicas: {len(summary['entidades_encontradas'])}")
            logger.info(f"Archivos con alta confianza (>0.7): {summary['archivos_con_alta_confianza']}")
            
        except Exception as e:
            logger.error(f"Error guardando reporte resumen: {e}")
    
    def cleanup(self):
        """Limpia archivos temporales"""
        for temp_dir in self.temp_dirs:
            try:
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir)
                    logger.debug(f"Directorio temporal eliminado: {temp_dir}")
            except Exception as e:
                logger.warning(f"Error eliminando directorio temporal {temp_dir}: {e}")

def main():
    """Función principal"""
    # Configuración
    descargas_dir = "descargas_seace"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_csv = f"seace_extraido_{timestamp}.csv"
    
    # Verificar que existe el directorio
    if not os.path.exists(descargas_dir):
        logger.error(f"Directorio no encontrado: {descargas_dir}")
        return
    
    # Crear directorio de logs si no existe
    os.makedirs("logs", exist_ok=True)
    
    logger.info("=== INICIANDO SCRIPT5 - EXTRACTOR SEACE ===")
    logger.info(f"Directorio fuente: {descargas_dir}")
    logger.info(f"Archivo destino: {output_csv}")
    
    # Crear extractor
    extractor = SeaceExtractor(descargas_dir, output_csv)
    
    try:
        # Extraer información de todos los archivos
        data = extractor.extract_all_files()
        
        if data:
            # Guardar en CSV
            extractor.save_to_csv(data)
            
            # Generar reporte resumen
            extractor.generate_summary_report(data)
            
            logger.info("=== EXTRACCIÓN COMPLETADA EXITOSAMENTE ===")
        else:
            logger.warning("No se extrajo información de ningún archivo")
    
    except Exception as e:
        logger.error(f"Error en la extracción: {e}")
    
    finally:
        # Limpiar archivos temporales
        extractor.cleanup()

if __name__ == "__main__":
    main()
