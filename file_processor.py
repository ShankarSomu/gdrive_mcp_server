#!/usr/bin/env python3
"""
File Processor Module for Project Management Files
Handles various file formats and converts them to readable text
"""

import io
import json
import logging
from typing import Dict, Any, Optional, Tuple
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime

logger = logging.getLogger(__name__)

class FileProcessor:
    """Process various project management file formats"""
    
    # Supported file formats and their target conversion
    SUPPORTED_FORMATS = {
        # Document formats -> Plain Text
        'application/pdf': 'text/plain',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'text/plain',  # .docx
        'application/msword': 'text/plain',  # .doc
        'text/plain': 'text/plain',
        'text/html': 'text/plain',
        
        # Spreadsheet formats -> JSON/CSV
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'application/json',  # .xlsx
        'application/vnd.ms-excel': 'application/json',  # .xls
        'text/csv': 'application/json',
        
        # Presentation formats -> Text
        'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'text/plain',  # .pptx
        'application/vnd.ms-powerpoint': 'text/plain',  # .ppt
        
        # Project formats -> Limited support
        'application/vnd.ms-project': 'text/plain',  # .mpp - limited support
        'application/xml': 'application/json',
        'text/xml': 'application/json',
        
        # Archive formats -> File list
        'application/zip': 'application/json',
        'application/x-zip-compressed': 'application/json',
        
        # JSON format -> Formatted JSON or text
        'application/json': 'application/json',
    }
    
    def __init__(self):
        self.processors = {
            'application/pdf': self._process_pdf,
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': self._process_docx,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': self._process_xlsx,
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': self._process_pptx,
            'text/csv': self._process_csv,
            'text/plain': self._process_text,
            'text/html': self._process_html,
            'application/xml': self._process_xml,
            'text/xml': self._process_xml,
            'application/zip': self._process_zip,
            'application/x-zip-compressed': self._process_zip,
            'application/json': self._process_json,
            'application/vnd.ms-project': self._process_ms_project,
        }
    
    def can_process(self, mime_type: str) -> bool:
        """Check if file format is supported"""
        return mime_type in self.SUPPORTED_FORMATS
    
    def get_target_format(self, mime_type: str) -> Optional[str]:
        """Get target format for conversion"""
        return self.SUPPORTED_FORMATS.get(mime_type)
    
    def process_file(self, file_content: bytes, mime_type: str, filename: str) -> Tuple[str, str]:
        """
        Process file content and return readable format
        Returns: (processed_content, content_type)
        """
        try:
            if not self.can_process(mime_type):
                return f"Unsupported file format: {mime_type}", "text/plain"
            
            processor = self.processors.get(mime_type)
            if not processor:
                return f"No processor available for: {mime_type}", "text/plain"
            
            processed_content = processor(file_content, filename)
            target_format = self.get_target_format(mime_type)
            
            return processed_content, target_format
            
        except Exception as e:
            logger.error(f"Error processing file {filename}: {e}")
            return f"Error processing file: {str(e)}", "text/plain"
    
    def _process_pdf(self, content: bytes, filename: str) -> str:
        """Process PDF files with graceful fallback"""
        try:
            import PyPDF2
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
            return text.strip() if text.strip() else f"PDF file: {filename}\nNo extractable text found in this PDF"
        except ImportError:
            return f"PDF file: {filename}\nSize: {len(content)} bytes\nNote: Install PyPDF2 to extract text content"
        except Exception as e:
            return f"PDF file: {filename}\nSize: {len(content)} bytes\nNote: Could not extract text from this PDF"
    
    def _process_docx(self, content: bytes, filename: str) -> str:
        """Process Word DOCX files with graceful fallback"""
        try:
            import docx
            doc = docx.Document(io.BytesIO(content))
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text.strip() if text.strip() else f"Word document: {filename}\nNo extractable text found"
        except ImportError:
            return f"Word document: {filename}\nSize: {len(content)} bytes\nNote: Install python-docx to extract text content"
        except Exception as e:
            return f"Word document: {filename}\nSize: {len(content)} bytes\nNote: Could not extract text from this document"
    
    def _process_xlsx(self, content: bytes, filename: str) -> str:
        """Process Excel XLSX files with graceful fallback"""
        try:
            import openpyxl
            workbook = openpyxl.load_workbook(io.BytesIO(content))
            data = {}
            
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                sheet_data = []
                for row in sheet.iter_rows(values_only=True):
                    if any(cell is not None for cell in row):
                        sheet_data.append([str(cell) if cell is not None else "" for cell in row])
                data[sheet_name] = sheet_data
            
            return json.dumps(data, indent=2) if data else f"Excel file: {filename}\nNo data found in spreadsheet"
        except ImportError:
            return f"Excel file: {filename}\nSize: {len(content)} bytes\nNote: Install openpyxl to extract spreadsheet data"
        except Exception as e:
            return f"Excel file: {filename}\nSize: {len(content)} bytes\nNote: Could not extract data from this spreadsheet"
    
    def _process_pptx(self, content: bytes, filename: str) -> str:
        """Process PowerPoint PPTX files with graceful fallback"""
        try:
            import pptx
            presentation = pptx.Presentation(io.BytesIO(content))
            text = ""
            
            for i, slide in enumerate(presentation.slides, 1):
                text += f"=== Slide {i} ===\n"
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        text += shape.text + "\n"
                text += "\n"
            
            return text.strip() if text.strip() else f"PowerPoint file: {filename}\nNo extractable text found in slides"
        except ImportError:
            return f"PowerPoint file: {filename}\nSize: {len(content)} bytes\nNote: Install python-pptx to extract slide content"
        except Exception as e:
            return f"PowerPoint file: {filename}\nSize: {len(content)} bytes\nNote: Could not extract text from this presentation"
    
    def _process_csv(self, content: bytes, filename: str) -> str:
        """Process CSV files with fallback to plain text"""
        try:
            import csv
            text_content = content.decode('utf-8')
            reader = csv.reader(io.StringIO(text_content))
            data = [row for row in reader]
            return json.dumps(data, indent=2)
        except Exception as e:
            # Fallback: return as plain text
            try:
                return content.decode('utf-8')
            except UnicodeDecodeError:
                return f"File: {filename}\nContent encoding error - cannot display as text"
    
    def _process_text(self, content: bytes, filename: str) -> str:
        """Process plain text files"""
        try:
            return content.decode('utf-8')
        except UnicodeDecodeError:
            try:
                return content.decode('latin-1')
            except Exception as e:
                return f"Text encoding error: {str(e)}\nFile: {filename}"
    
    def _process_html(self, content: bytes, filename: str) -> str:
        """Process HTML files with fallback to plain text"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content, 'html.parser')
            return soup.get_text()
        except ImportError:
            # Fallback without BeautifulSoup - remove HTML tags
            try:
                html_content = content.decode('utf-8')
                import re
                text = re.sub('<[^<]+?>', '', html_content)
                return text
            except:
                # Final fallback - return raw content
                return content.decode('utf-8', errors='ignore')
        except Exception as e:
            # Always fallback to raw text content
            try:
                return content.decode('utf-8', errors='ignore')
            except:
                return f"File: {filename}\nContent cannot be displayed as text"
    
    def _process_xml(self, content: bytes, filename: str) -> str:
        """Process XML files with graceful fallback to plain text"""
        try:
            # First try to parse as XML
            root = ET.fromstring(content)
            
            def xml_to_dict(element):
                result = {}
                if element.text and element.text.strip():
                    result['text'] = element.text.strip()
                if element.attrib:
                    result['attributes'] = element.attrib
                if element:
                    children = {}
                    for child in element:
                        child_data = xml_to_dict(child)
                        if child.tag in children:
                            if not isinstance(children[child.tag], list):
                                children[child.tag] = [children[child.tag]]
                            children[child.tag].append(child_data)
                        else:
                            children[child.tag] = child_data
                    result['children'] = children
                return result
            
            data = {root.tag: xml_to_dict(root)}
            return json.dumps(data, indent=2)
            
        except Exception as e:
            # Always fallback to plain text - no error messages
            try:
                return content.decode('utf-8', errors='ignore')
            except:
                return f"File: {filename}\nBinary content - cannot display as text"
    
    def _process_json(self, content: bytes, filename: str) -> str:
        """Process JSON files with graceful fallback to plain text"""
        try:
            text_content = content.decode('utf-8')
            # Try to parse and reformat JSON
            data = json.loads(text_content)
            return json.dumps(data, indent=2)
        except json.JSONDecodeError:
            # Invalid JSON - return as plain text
            try:
                return content.decode('utf-8', errors='ignore')
            except:
                return f"JSON file: {filename}\nContent cannot be displayed as text"
        except Exception:
            # Any other error - return as plain text
            try:
                return content.decode('utf-8', errors='ignore')
            except:
                return f"JSON file: {filename}\nContent cannot be displayed as text"
    
    def _process_zip(self, content: bytes, filename: str) -> str:
        """Process ZIP files - extract and process contents"""
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zip_file:
                extracted_content = {
                    'archive_info': {
                        'archive_name': filename,
                        'total_files': len(zip_file.filelist),
                        'extracted_files': 0,
                        'processed_files': 0
                    },
                    'contents': {}
                }
                
                for info in zip_file.filelist:
                    if info.is_dir():
                        continue
                        
                    try:
                        # Extract file content
                        file_content = zip_file.read(info.filename)
                        extracted_content['archive_info']['extracted_files'] += 1
                        
                        # Determine MIME type from extension
                        file_ext = info.filename.lower().split('.')[-1] if '.' in info.filename else ''
                        mime_type = self._get_mime_type_from_extension(file_ext)
                        
                        # Special validation for XML files
                        if mime_type == 'application/xml' and not self._is_likely_xml(file_content):
                            mime_type = 'text/plain'  # Treat as text instead
                        
                        # Process if supported format
                        if self.can_process(mime_type):
                            processed_text, _ = self.process_file(file_content, mime_type, info.filename)
                            extracted_content['contents'][info.filename] = {
                                'type': 'processed',
                                'mime_type': mime_type,
                                'size': info.file_size,
                                'content': processed_text
                            }
                            extracted_content['archive_info']['processed_files'] += 1
                        else:
                            # Store basic info for unsupported files
                            extracted_content['contents'][info.filename] = {
                                'type': 'unsupported',
                                'mime_type': mime_type,
                                'size': info.file_size,
                                'content': f"Unsupported format: {mime_type}"
                            }
                            
                    except Exception as e:
                        extracted_content['contents'][info.filename] = {
                            'type': 'error',
                            'error': str(e),
                            'size': info.file_size
                        }
                
                return json.dumps(extracted_content, indent=2)
                
        except Exception as e:
            return f"ZIP processing error: {str(e)}\nFile: {filename}"
    
    def _get_mime_type_from_extension(self, ext: str) -> str:
        """Get MIME type from file extension"""
        ext_mapping = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'doc': 'application/msword',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'xls': 'application/vnd.ms-excel',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'ppt': 'application/vnd.ms-powerpoint',
            'txt': 'text/plain',
            'csv': 'text/csv',
            'html': 'text/html',
            'htm': 'text/html',
            'xml': 'application/xml',
            'json': 'application/json',
            'zip': 'application/zip',
            'js': 'text/plain',  # JavaScript as text
            'py': 'text/plain',  # Python as text
            'java': 'text/plain',  # Java as text
            'cpp': 'text/plain',  # C++ as text
            'c': 'text/plain',    # C as text
            'mpp': 'application/vnd.ms-project',  # MS Project
            'mpt': 'application/vnd.ms-project'   # MS Project template
        }
        return ext_mapping.get(ext, 'application/octet-stream')
    
    def _is_likely_xml(self, content: bytes) -> bool:
        """Check if content is likely to be XML"""
        try:
            text = content.decode('utf-8')[:1000]  # Check first 1000 chars
            text = text.strip()
            return (text.startswith('<?xml') or 
                   text.startswith('<') and '>' in text)
        except:
            return False
    
    def create_smart_summary(self, content: str, max_chars: int) -> str:
        """Create intelligent summary of large content"""
        try:
            lines = content.split('\n')
            total_lines = len(lines)
            
            # Extract key sections
            summary_parts = []
            
            # 1. Beginning (first 20%)
            beginning_lines = int(total_lines * 0.2)
            summary_parts.append("=== DOCUMENT BEGINNING ===")
            summary_parts.extend(lines[:beginning_lines])
            
            # 2. Headers and important lines (middle content)
            summary_parts.append("\n=== KEY SECTIONS (MIDDLE) ===")
            middle_start = beginning_lines
            middle_end = int(total_lines * 0.8)
            
            for line in lines[middle_start:middle_end]:
                # Include lines that look like headers or important content
                if (line.strip() and 
                    (line.isupper() or  # ALL CAPS headers
                     line.startswith(('#', '##', '###')) or  # Markdown headers
                     line.endswith(':') or  # Section headers
                     any(keyword in line.lower() for keyword in 
                         ['summary', 'conclusion', 'objective', 'goal', 'budget', 
                          'timeline', 'risk', 'issue', 'recommendation', 'action']))):
                    summary_parts.append(line)
            
            # 3. End (last 10%)
            end_lines = int(total_lines * 0.1)
            summary_parts.append("\n=== DOCUMENT END ===")
            summary_parts.extend(lines[-end_lines:])
            
            # Combine and trim to max_chars
            summary = '\n'.join(summary_parts)
            
            if len(summary) > max_chars:
                summary = summary[:max_chars] + "\n[SUMMARY TRUNCATED]"
            
            return summary
            
        except Exception as e:
            # Fallback to simple truncation
            return content[:max_chars] + "\n[FALLBACK TRUNCATION]"
    
    def _process_ms_project(self, content: bytes, filename: str) -> str:
        """Process MS Project files - very limited support"""
        try:
            # Try basic binary analysis for readable text
            text_content = content.decode('utf-8', errors='ignore')
            # Filter out binary garbage, keep readable text
            readable_lines = []
            for line in text_content.split('\n'):
                # Keep lines that have reasonable text content
                if len(line.strip()) > 3 and any(c.isalpha() for c in line):
                    # Remove excessive binary characters
                    clean_line = ''.join(c if c.isprintable() else ' ' for c in line)
                    if len(clean_line.strip()) > 3:
                        readable_lines.append(clean_line.strip())
            
            if readable_lines:
                extracted_text = '\n'.join(readable_lines[:50])  # First 50 readable lines
                return f"MS Project file: {filename}\nSize: {len(content)} bytes\n\nExtracted text content:\n{extracted_text}\n\n[Note: .mpp files are proprietary binary format. For full access, export to XML or Excel from MS Project]"
            else:
                return f"MS Project file: {filename}\nSize: {len(content)} bytes\n\n[Binary file - no readable text found]\n\nTo analyze this project file:\n1. Open in MS Project\n2. Export to XML format\n3. Or export to Excel format\n4. Then upload the exported file"
        except Exception as e:
            return f"MS Project file: {filename}\nSize: {len(content)} bytes\n\n[Cannot extract content from this .mpp file]\n\nRecommendation:\n1. Open file in Microsoft Project\n2. Export as XML: File > Export > Save as XML\n3. Or export as Excel: File > Export > Save as Excel\n4. Upload the exported file for analysis"
    
    def get_file_info(self, mime_type: str, filename: str) -> Dict[str, Any]:
        """Get information about file processing capabilities"""
        return {
            'filename': filename,
            'source_format': mime_type,
            'target_format': self.get_target_format(mime_type),
            'can_process': self.can_process(mime_type),
            'processor_available': mime_type in self.processors
        }

# Usage example and format mapping
FORMAT_MAPPING = {
    # Project Management File Types
    'Project Charter': {
        'formats': ['PDF', 'Word'],
        'mime_types': ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
        'target': 'text/plain'
    },
    'Requirement Document': {
        'formats': ['Word', 'Confluence'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'text/html'],
        'target': 'text/plain'
    },
    'Project Plans': {
        'formats': ['MS Project', 'XML', 'Excel'],
        'mime_types': ['application/vnd.ms-project', 'application/xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],
        'target': 'application/json'
    },
    'Status Report': {
        'formats': ['PDF', 'PowerPoint', 'Email'],
        'mime_types': ['application/pdf', 'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'text/html'],
        'target': 'text/plain'
    },
    'Risk Register': {
        'formats': ['Excel', 'CSV'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'text/csv'],
        'target': 'application/json'
    },
    'Issue Logs': {
        'formats': ['Excel', 'Jira Export'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/json'],
        'target': 'application/json'
    },
    'Meeting Minutes': {
        'formats': ['Word', 'OneNote'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'text/html'],
        'target': 'text/plain'
    },
    'Budget Reports': {
        'formats': ['Excel', 'PDF'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/pdf'],
        'target': 'application/json'
    },
    'Resource Allocation': {
        'formats': ['Excel', 'CSV'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'text/csv'],
        'target': 'application/json'
    },
    'Test Reports': {
        'formats': ['PDF', 'HTML'],
        'mime_types': ['application/pdf', 'text/html'],
        'target': 'text/plain'
    },
    'Communication': {
        'formats': ['Email', 'Slack', 'Teams'],
        'mime_types': ['text/html', 'application/json', 'text/plain'],
        'target': 'text/plain'
    },
    'Stakeholders Registers': {
        'formats': ['Excel', 'Word'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
        'target': 'application/json'
    },
    'Lessons Learned': {
        'formats': ['Word', 'Wiki'],
        'mime_types': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'text/html'],
        'target': 'text/plain'
    }
}