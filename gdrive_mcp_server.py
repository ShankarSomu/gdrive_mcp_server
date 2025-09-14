#!/usr/bin/env python3
"""
Google Drive MCP Server - Enhanced with Folder Selection
Provides folder-scoped access with interactive folder selection
"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
import os
import io
import webbrowser
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server import NotificationOptions, Server
import mcp.server.stdio
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from file_processor import FileProcessor

# Google Drive API scopes
SCOPES = ['https://www.googleapis.com/auth/drive']

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gdrive-mcp-server")

# Add file handler for debugging
file_handler = logging.FileHandler('gdrive_mcp_debug.log')
file_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

class GoogleDriveMCPServer:
    def __init__(self):
        self.service = None
        self.creds = None
        self.selected_folder_id = None
        # Force config file to project directory
        self.folder_config_file = r"c:\Users\shank\projects\gdrive_mcp_server\gdrive_folder_config.json"
        # Initialize file processor
        self.file_processor = FileProcessor()
        
    async def authenticate(self, credentials_file: str, token_file: str = "token.json"):
        """Authenticate with Google Drive API"""
        creds = None
        
        # Load existing token if available
        if os.path.exists(token_file):
            creds = Credentials.from_authorized_user_file(token_file, SCOPES)
        
        # If there are no (valid) credentials available, let the user log in
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception as e:
                    logger.warning(f"Token refresh failed: {e}")
                    creds = None
            
            if not creds or not creds.valid:
                flow = InstalledAppFlow.from_client_secrets_file(
                    credentials_file, SCOPES)
                
                # Try to run local server, fallback to console if it fails
                try:
                    print("Starting OAuth flow...")
                    print("A browser window will open for authentication.")
                    print("If it doesn't open automatically, copy the URL from the browser and visit it manually.")
                    
                    creds = flow.run_local_server(
                        port=0,  # Use any available port
                        open_browser=True,
                        access_type='offline',
                        prompt='consent'
                    )
                except Exception as e:
                    logger.warning(f"Local server flow failed: {e}")
                    print("\nFalling back to console-based authentication...")
                    creds = flow.run_console()
            
            # Save the credentials for the next run
            with open(token_file, 'w') as token:
                token.write(creds.to_json())
        
        self.creds = creds
        self.service = build('drive', 'v3', credentials=creds)
        logger.info("Successfully authenticated with Google Drive")

    def load_folder_config(self):
        """Load previously selected folder configuration"""
        if os.path.exists(self.folder_config_file):
            try:
                with open(self.folder_config_file, 'r') as f:
                    config = json.load(f)
                    config_folder_id = config.get('folder_id')
                    logger.info(f"LOAD_CONFIG: File contains folder_id = {config_folder_id}")
                    logger.info(f"LOAD_CONFIG: Current self.selected_folder_id = {self.selected_folder_id}")
                    
                    # Only set if not already set (to avoid overriding validated folder ID)
                    if not self.selected_folder_id:
                        self.selected_folder_id = config_folder_id
                        logger.info(f"LOAD_CONFIG: Set self.selected_folder_id = {self.selected_folder_id}")
                    else:
                        logger.info(f"LOAD_CONFIG: Keeping existing self.selected_folder_id = {self.selected_folder_id}")
                    
                    folder_name = config.get('folder_name', 'Unknown')
                    if self.selected_folder_id:
                        logger.info(f"Loaded saved folder configuration: {folder_name} ({self.selected_folder_id})")
                        return True
            except Exception as e:
                logger.error(f"Error loading folder config: {e}")
        return False

    def save_folder_config(self, folder_id: str, folder_name: str):
        """Save selected folder configuration"""
        config = {
            'folder_id': folder_id,
            'folder_name': folder_name,
            'selected_at': json.dumps(str(asyncio.get_event_loop().time()))
        }
        try:
            with open(self.folder_config_file, 'w') as f:
                json.dump(config, f, indent=2)
            logger.info(f"Saved folder configuration: {folder_name} ({folder_id})")
        except Exception as e:
            logger.error(f"Error saving folder config: {e}")

    async def interactive_folder_selection(self):
        """Interactive folder selection workflow"""
        print("\n" + "="*60)
        print("GOOGLE DRIVE FOLDER SELECTION")
        print("="*60)
        
        # Check if there's a saved configuration
        if self.selected_folder_id:
            folder_info = await self.get_folder_info(self.selected_folder_id)
            if folder_info:
                folder_name = folder_info.get('name', 'Unknown')
                print(f"\nCurrently configured folder: {folder_name}")
                print(f"Folder ID: {self.selected_folder_id}")
                
                while True:
                    choice = input("\nDo you want to:\n1. Keep current folder\n2. Select new folder\n3. Browse in web browser\nEnter choice (1/2/3): ").strip()
                    
                    if choice == '1':
                        print(f"Keeping current folder: {folder_name}")
                        return self.selected_folder_id
                    elif choice == '2':
                        break  # Continue to folder selection
                    elif choice == '3':
                        self.open_drive_in_browser()
                        break  # Continue to folder selection
                    else:
                        print("Invalid choice. Please enter 1, 2, or 3.")
            else:
                print("Saved folder no longer exists or is inaccessible. Selecting new folder...")

        # Folder selection methods
        print("\nHow would you like to select a folder?")
        print("1. Browse folders interactively")
        print("2. Enter folder ID directly")
        print("3. Open Google Drive in browser to copy folder ID")
        print("4. Use root folder (entire Drive)")
        
        while True:
            method = input("Enter choice (1/2/3/4): ").strip()
            
            if method == '1':
                folder_id = await self.browse_folders_interactive()
                if folder_id:
                    return folder_id
                    
            elif method == '2':
                folder_id = input("\nEnter Google Drive folder ID: ").strip()
                if await self.validate_folder(folder_id):
                    return folder_id
                    
            elif method == '3':
                self.open_drive_in_browser()
                print("\n1. Navigate to your desired folder in the browser")
                print("2. Copy the folder ID from the URL (after /folders/)")
                print("3. Come back here and enter the folder ID")
                folder_id = input("\nEnter the folder ID: ").strip()
                if await self.validate_folder(folder_id):
                    return folder_id
                    
            elif method == '4':
                print("Using root folder (entire Google Drive)")
                self.selected_folder_id = None
                self.save_folder_config("root", "Google Drive Root")
                return None
                
            else:
                print("Invalid choice. Please enter 1, 2, 3, or 4.")
                continue
                
            print("Invalid folder ID or folder not accessible. Please try again.")

    def open_drive_in_browser(self):
        """Open Google Drive in web browser"""
        drive_url = "https://drive.google.com/drive/my-drive"
        try:
            webbrowser.open(drive_url)
            print(f"Opening Google Drive in browser: {drive_url}")
        except Exception as e:
            print(f"Could not open browser automatically. Please visit: {drive_url}")
            logger.error(f"Error opening browser: {e}")

    async def browse_folders_interactive(self, parent_folder_id: str = None, level: int = 0) -> Optional[str]:
        """Interactive folder browsing"""
        try:
            folders = await self.list_folders(parent_folder_id)
            
            if not folders:
                if level == 0:
                    print("No folders found in your Google Drive.")
                else:
                    print("No subfolders found.")
                return None
            
            print(f"\n{'  ' * level}Available folders:")
            for i, folder in enumerate(folders, 1):
                print(f"{'  ' * level}{i}. {folder['name']}")
            
            if level > 0:
                print(f"{'  ' * level}{len(folders) + 1}. Go back")
                print(f"{'  ' * level}{len(folders) + 2}. Select current folder")
            
            print(f"{'  ' * level}0. Cancel")
            
            while True:
                try:
                    choice = input(f"{'  ' * level}Enter choice: ").strip()
                    
                    if choice == '0':
                        return None
                        
                    choice_num = int(choice)
                    
                    if 1 <= choice_num <= len(folders):
                        selected_folder = folders[choice_num - 1]
                        folder_id = selected_folder['id']
                        folder_name = selected_folder['name']
                        
                        print(f"{'  ' * level}Selected: {folder_name}")
                        
                        # Ask what to do with selected folder
                        print(f"{'  ' * level}1. Use this folder")
                        print(f"{'  ' * level}2. Browse into this folder") 
                        
                        while True:
                            action = input(f"{'  ' * level}Enter choice (1/2): ").strip()
                            if action == '1':
                                self.selected_folder_id = folder_id
                                self.save_folder_config(folder_id, folder_name)
                                print(f"Folder selected: {folder_name}")
                                return folder_id
                            elif action == '2':
                                result = await self.browse_folders_interactive(folder_id, level + 1)
                                if result:
                                    return result
                                break  # Return to folder list
                            else:
                                print("Invalid choice. Enter 1 or 2.")
                    
                    elif level > 0 and choice_num == len(folders) + 1:
                        return None  # Go back
                    elif level > 0 and choice_num == len(folders) + 2:
                        # Select current folder
                        if parent_folder_id:
                            folder_info = await self.get_folder_info(parent_folder_id)
                            if folder_info:
                                self.selected_folder_id = parent_folder_id
                                self.save_folder_config(parent_folder_id, folder_info['name'])
                                print(f"Current folder selected: {folder_info['name']}")
                                return parent_folder_id
                        return None
                    else:
                        print("Invalid choice.")
                        
                except ValueError:
                    print("Please enter a valid number.")
                    
        except Exception as e:
            logger.error(f"Error browsing folders: {e}")
            print(f"Error browsing folders: {e}")
            return None

    async def list_folders(self, parent_folder_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List folders in Google Drive"""
        try:
            query = "mimeType='application/vnd.google-apps.folder' and trashed=false"
            if parent_folder_id:
                query += f" and '{parent_folder_id}' in parents"
            else:
                query += " and 'root' in parents"
            
            results = self.service.files().list(
                q=query,
                pageSize=100,
                fields="files(id, name, modifiedTime)",
                orderBy="name",
                corpora="allDrives",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True
            ).execute()
            
            return results.get('files', [])
            
        except HttpError as error:
            logger.error(f"Error listing folders: {error}")
            return []

    async def validate_folder(self, folder_id: str) -> bool:
        """Validate that folder exists and is accessible"""
        try:
            # Get folder info with shortcut details
            folder = self.service.files().get(
                fileId=folder_id,
                fields="id, name, mimeType, shortcutDetails",
                supportsAllDrives=True
            ).execute()
            
            # Unwrap shortcuts to get actual folder ID
            actual_folder_id = folder_id
            if folder.get('mimeType') == 'application/vnd.google-apps.shortcut':
                shortcut_details = folder.get('shortcutDetails', {})
                actual_folder_id = shortcut_details.get('targetId')
                if actual_folder_id:
                    print(f"Shortcut detected. Resolving to actual folder ID: {actual_folder_id}")
                    # Get the actual folder info
                    folder = self.service.files().get(
                        fileId=actual_folder_id,
                        fields="id, name, mimeType",
                        supportsAllDrives=True
                    ).execute()
            
            logger.info(f"Entered folder ID: {folder_id}, Resolved folder ID: {actual_folder_id}")
            
            if folder and folder.get('mimeType') == 'application/vnd.google-apps.folder':
                folder_name = folder.get('name', 'Unknown')
                # Save the validated folder ID
                self.selected_folder_id = actual_folder_id
                self.save_folder_config(actual_folder_id, folder_name)
                print(f"Folder validated: {folder_name}")
                
                # Test file listing with resolved ID
                test_files = await self.list_files(actual_folder_id)
                print(f"Test: Found {len(test_files)} files in this folder")
                
                return True
        except Exception as e:
            logger.error(f"Error validating folder {folder_id}: {e}")
            print(f"Error accessing folder: {e}")
        return False

    async def get_folder_info(self, folder_id: str) -> Optional[Dict[str, Any]]:
        """Get folder information"""
        try:
            folder = self.service.files().get(
                fileId=folder_id,
                fields="id, name, mimeType, modifiedTime",
                supportsAllDrives=True
            ).execute()
            return folder
        except HttpError as error:
            logger.error(f"Error getting folder info for {folder_id}: {error}")
            return None
    
    async def list_files(self, folder_id: Optional[str] = None, query: Optional[str] = None) -> List[Dict[str, Any]]:
        """List files in Google Drive - now folder-scoped"""
        try:
            # Use selected folder if no specific folder provided
            if folder_id is None and self.selected_folder_id:
                folder_id = self.selected_folder_id
            
            # Require folder selection - no access to entire drive
            if not folder_id:
                raise PermissionError("No folder selected. Please select a folder first.")
            
            # Build query - list all files in the folder
            search_query = f"'{folder_id}' in parents and trashed=false"
            if query:
                search_query += f" and {query}"
            
            logger.info(f"=== LIST_FILES CALL ===")
            logger.info(f"Input folder_id: {folder_id}")
            logger.info(f"Search query: {search_query}")
            logger.info(f"self.selected_folder_id: {self.selected_folder_id}")
            
            items = []
            page_token = None
            
            while True:
                results = self.service.files().list(
                    q=search_query,
                    pageSize=1000,
                    pageToken=page_token,
                    corpora="allDrives",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                    fields="nextPageToken, files(id, name, mimeType, size, modifiedTime, webViewLink, parents)"
                ).execute()
                
                batch_items = results.get('files', [])
                logger.info(f"Found {len(batch_items)} files in this batch")
                if batch_items:
                    first_file = batch_items[0]
                    logger.info(f"First file parent: {first_file.get('parents', [])}")
                    logger.info(f"Expected parent: {folder_id}")
                items.extend(batch_items)
                page_token = results.get('nextPageToken')
                
                if not page_token:
                    break
            
            logger.info(f"Total files found: {len(items)}")
            
            # Optional: Add folder context
            if self.selected_folder_id:
                folder_info = await self.get_folder_info(self.selected_folder_id)
                if folder_info:
                    logger.info(f"Listing files from folder: {folder_info['name']}")
            
            return items
        
        except HttpError as error:
            logger.error(f"An error occurred: {error}")
            return []

    
    async def get_file_content(self, file_id: str) -> bytes:
        """Download file content - validates file is in selected folder"""
        try:
            # Require folder selection
            if not self.selected_folder_id:
                raise PermissionError("No folder selected. Please select a folder first.")
            
            # Check if file is in allowed folder (security check)
            file_metadata = await self.get_file_metadata(file_id)
            parents = file_metadata.get('parents', [])
            if self.selected_folder_id not in parents:
                raise PermissionError(f"File {file_id} is not in the selected folder scope")
            
            request = self.service.files().get_media(fileId=file_id)
            file_io = io.BytesIO()
            downloader = MediaIoBaseDownload(file_io, request)
            done = False
            while done is False:
                status, done = downloader.next_chunk()
            
            return file_io.getvalue()
            
        except HttpError as error:
            logger.error(f"An error occurred downloading file {file_id}: {error}")
            raise
    
    async def get_file_metadata(self, file_id: str) -> Dict[str, Any]:
        """Get file metadata - validates file is in selected folder"""
        file = self.service.files().get(
            fileId=file_id,
            fields="id, name, mimeType, size, modifiedTime, webViewLink, parents",
            supportsAllDrives=True
        ).execute()

        # Security check: ensure file is in selected folder for downloads only
        if self.selected_folder_id and self.selected_folder_id not in file.get('parents', []):
            raise PermissionError(f"File {file_id} is not in the selected folder scope")
        
        return file


def get_config_folder_id():
    """Read folder ID directly from config file"""
    try:
        # Force config file to project directory
        config_path = r"c:\Users\shank\projects\gdrive_mcp_server\gdrive_folder_config.json"
        logger.info(f"CONFIG FILE PATH: {config_path}")
        with open(config_path, 'r') as f:
            raw_content = f.read()
            logger.info(f"CONFIG FILE RAW CONTENT: {raw_content}")
            f.seek(0)
            config = json.load(f)
            logger.info(f"CONFIG FILE PARSED: {config}")
            folder_id = config.get('folder_id')
            logger.info(f"CONFIG FILE READ: folder_id = {folder_id}")
            return folder_id
    except Exception as e:
        logger.error(f"CONFIG FILE ERROR: {e}")
        return None

# Initialize MCP server
server = Server("gdrive-mcp-server")
gdrive_server = GoogleDriveMCPServer()

@server.list_resources()
async def handle_list_resources() -> list[types.Resource]:
    """List available Google Drive resources"""
    return [
        types.Resource(
            uri="gdrive://files",
            name="Google Drive Files",
            description="Access to files in selected Google Drive folder",
            mimeType="application/json",
        )
    ]

@server.read_resource()
async def handle_read_resource(uri: str) -> str:
    """Read Google Drive resource"""
    if uri == "gdrive://files":
        # Get folder ID from config file
        config_folder_id = get_config_folder_id()
        logger.info(f"=== READ_RESOURCE CALL ===")
        logger.info(f"Using folder_id: {config_folder_id}")
        files = await gdrive_server.list_files(config_folder_id)
        return json.dumps(files, indent=2)
    else:
        raise ValueError(f"Unknown resource: {uri}")

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    """List available tools"""
    return [
        types.Tool(
            name="list_gdrive_files",
            description="List files in the selected Google Drive folder",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "string",
                        "description": "Specific folder ID (optional - uses selected folder by default)"
                    },
                    "query": {
                        "type": "string", 
                        "description": "Search query for filtering files (optional)"
                    }
                }
            }
        ),
        types.Tool(
            name="get_gdrive_file",
            description="Download a file from the selected Google Drive folder",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Google Drive file ID"
                    }
                },
                "required": ["file_id"]
            }
        ),
        types.Tool(
            name="get_gdrive_file_metadata",
            description="Get metadata for a file in the selected Google Drive folder",
            inputSchema={
                "type": "object", 
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Google Drive file ID"
                    }
                },
                "required": ["file_id"]
            }
        ),
        types.Tool(
            name="change_gdrive_folder",
            description="Change the selected Google Drive folder",
            inputSchema={
                "type": "object",
                "properties": {
                    "interactive": {
                        "type": "boolean",
                        "description": "Use interactive folder selection (default: true)",
                        "default": True
                    }
                }
            }
        ),
        types.Tool(
            name="get_current_folder_info",
            description="Get information about the currently selected folder",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        types.Tool(
            name="get_file_processing_info",
            description="Get information about file processing capabilities and supported formats",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Optional file ID to check specific file processing capability"
                    }
                }
            }
        ),
        types.Tool(
            name="extract_and_analyze_archive",
            description="Extract and analyze contents of ZIP/archive files for comprehensive analysis",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Google Drive file ID of the archive file"
                    },
                    "analysis_focus": {
                        "type": "string",
                        "description": "Focus area for analysis (e.g., 'project_documents', 'financial_data', 'technical_specs')",
                        "default": "general"
                    }
                },
                "required": ["file_id"]
            }
        ),
        types.Tool(
            name="get_file_chunk",
            description="Get a specific chunk/section of a large file for detailed analysis",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Google Drive file ID"
                    },
                    "start_char": {
                        "type": "integer",
                        "description": "Starting character position (default: 0)",
                        "default": 0
                    },
                    "chunk_size": {
                        "type": "integer",
                        "description": "Number of characters to retrieve (default: 50000)",
                        "default": 50000
                    }
                },
                "required": ["file_id"]
            }
        ),
        types.Tool(
            name="get_document_overview",
            description="Get a structured overview of a large document with key sections and summary",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "Google Drive file ID"
                    },
                    "max_sections": {
                        "type": "integer",
                        "description": "Maximum number of sections to extract (default: 10)",
                        "default": 10
                    }
                },
                "required": ["file_id"]
            }
        )
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    """Handle tool calls"""
    try:
        if name == "list_gdrive_files":
            # Get folder ID from config file
            config_folder_id = get_config_folder_id()
            folder_id = arguments.get("folder_id") or config_folder_id
            query = arguments.get("query")
            
            logger.info(f"=== MCP TOOL CALL: list_gdrive_files ===")
            logger.info(f"arguments.folder_id: {arguments.get('folder_id')}")
            logger.info(f"config_folder_id: {config_folder_id}")
            logger.info(f"selected_folder_id: {gdrive_server.selected_folder_id}")
            logger.info(f"FINAL folder_id: {folder_id}")
            logger.info(f"query: {query}")
            
            files = await gdrive_server.list_files(folder_id, query)
            logger.info(f"Returning {len(files)} files to MCP client")
            
            if not files:
                return [types.TextContent(
                    type="text",
                    text="No files found in the selected folder."
                )]
            
            return [types.TextContent(
                type="text",
                text=json.dumps(files, indent=2)
            )]

        elif name == "get_gdrive_file":
            file_id = arguments.get("file_id")
            if not file_id:
                return [types.TextContent(type="text", text="file_id is required")]
            
            # Get file metadata first
            metadata = await gdrive_server.get_file_metadata(file_id)
            filename = metadata.get('name', 'unknown')
            mime_type = metadata.get('mimeType', 'application/octet-stream')
            
            # Download file content
            content = await gdrive_server.get_file_content(file_id)
            
            # Process file if supported format
            if gdrive_server.file_processor.can_process(mime_type):
                processed_content, target_format = gdrive_server.file_processor.process_file(
                    content, mime_type, filename
                )
                
                # Smart content handling based on size
                max_chars = 100000  # ~25K tokens, safe for Claude
                header = f"File: {filename}\nOriginal format: {mime_type}\nProcessed format: {target_format}\nSize: {len(processed_content)} characters\n\n"
                
                if len(processed_content) > max_chars:
                    # Create intelligent summary instead of simple truncation
                    summary_content = gdrive_server.file_processor.create_smart_summary(
                        processed_content, max_chars - 2000  # Leave room for header/footer
                    )
                    footer = f"\n\n[SMART SUMMARY - Key sections extracted from {len(processed_content)} characters. Use 'get_file_chunk' for detailed sections.]"
                    final_content = header + summary_content + footer
                else:
                    final_content = header + processed_content
                
                return [types.TextContent(
                    type="text",
                    text=final_content
                )]
            else:
                # Fallback to base64 for unsupported formats
                import base64
                encoded_content = base64.b64encode(content).decode('utf-8')
                return [types.TextContent(
                    type="text", 
                    text=f"File: {filename}\nFormat: {mime_type} (unsupported for text extraction)\nContent (base64 encoded):\n{encoded_content}"
                )]

        elif name == "get_gdrive_file_metadata":
            file_id = arguments.get("file_id")
            if not file_id:
                return [types.TextContent(type="text", text="file_id is required")]
            
            metadata = await gdrive_server.get_file_metadata(file_id)
            return [types.TextContent(
                type="text",
                text=json.dumps(metadata, indent=2)
            )]

        elif name == "change_gdrive_folder":
            return [types.TextContent(
                type="text",
                text="Use --setup flag when starting the server to change folders. Interactive selection not available via MCP."
            )]

        elif name == "get_current_folder_info":
            logger.info(f"get_current_folder_info: selected_folder_id = {gdrive_server.selected_folder_id}")
            if gdrive_server.selected_folder_id:
                folder_info = await gdrive_server.get_folder_info(gdrive_server.selected_folder_id)
                if folder_info:
                    return [types.TextContent(
                        type="text",
                        text=(
                            f"Current folder: {folder_info['name']}\n"
                            f"Folder ID: {gdrive_server.selected_folder_id}\n"
                            f"Last modified: {folder_info.get('modifiedTime', 'Unknown')}"
                        )
                    )]
                else:
                    return [types.TextContent(
                        type="text",
                        text="Selected folder no longer exists or is inaccessible."
                    )]
            else:
                return [types.TextContent(
                    type="text",
                    text="No folder selected. Please select a folder first using change_gdrive_folder."
                )]

        elif name == "get_file_processing_info":
            file_id = arguments.get("file_id")
            
            if file_id:
                # Get specific file processing info
                try:
                    metadata = await gdrive_server.get_file_metadata(file_id)
                    filename = metadata.get('name', 'unknown')
                    mime_type = metadata.get('mimeType', 'application/octet-stream')
                    
                    file_info = gdrive_server.file_processor.get_file_info(mime_type, filename)
                    return [types.TextContent(
                        type="text",
                        text=json.dumps(file_info, indent=2)
                    )]
                except Exception as e:
                    return [types.TextContent(
                        type="text",
                        text=f"Error getting file info: {str(e)}"
                    )]
            else:
                # Get general processing capabilities
                from file_processor import FORMAT_MAPPING
                info = {
                    "supported_formats": gdrive_server.file_processor.SUPPORTED_FORMATS,
                    "project_file_types": FORMAT_MAPPING
                }
                return [types.TextContent(
                    type="text",
                    text=json.dumps(info, indent=2)
                )]

        elif name == "extract_and_analyze_archive":
            file_id = arguments.get("file_id")
            analysis_focus = arguments.get("analysis_focus", "general")
            
            if not file_id:
                return [types.TextContent(type="text", text="file_id is required")]
            
            try:
                # Get file metadata
                metadata = await gdrive_server.get_file_metadata(file_id)
                filename = metadata.get('name', 'unknown')
                mime_type = metadata.get('mimeType', 'application/octet-stream')
                
                # Check if it's an archive file
                if mime_type not in ['application/zip', 'application/x-zip-compressed']:
                    return [types.TextContent(
                        type="text",
                        text=f"File '{filename}' is not a ZIP archive (type: {mime_type})"
                    )]
                
                # Download and process archive
                content = await gdrive_server.get_file_content(file_id)
                processed_content, _ = gdrive_server.file_processor.process_file(
                    content, mime_type, filename
                )
                
                # Create analysis summary
                import json as json_lib
                archive_data = json_lib.loads(processed_content)
                
                summary = f"""ARCHIVE ANALYSIS REPORT
{'='*50}
Archive: {filename}
Analysis Focus: {analysis_focus}

SUMMARY:
- Total files: {archive_data['archive_info']['total_files']}
- Extracted files: {archive_data['archive_info']['extracted_files']}
- Processed files: {archive_data['archive_info']['processed_files']}

CONTENTS ANALYSIS:
"""
                
                for file_path, file_info in archive_data['contents'].items():
                    summary += f"\n📁 {file_path}\n"
                    summary += f"   Type: {file_info['type']} ({file_info.get('mime_type', 'unknown')})\n"
                    summary += f"   Size: {file_info.get('size', 0)} bytes\n"
                    
                    if file_info['type'] == 'processed' and file_info.get('content'):
                        content_preview = file_info['content'][:500] + "..." if len(file_info['content']) > 500 else file_info['content']
                        summary += f"   Content Preview:\n   {content_preview}\n"
                    elif file_info['type'] == 'error':
                        summary += f"   Error: {file_info.get('error', 'Unknown error')}\n"
                
                summary += f"\n\nFULL EXTRACTED DATA:\n{processed_content}"
                
                return [types.TextContent(
                    type="text",
                    text=summary
                )]
                
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"Error processing archive: {str(e)}"
                )]

        elif name == "get_file_chunk":
            file_id = arguments.get("file_id")
            start_char = arguments.get("start_char", 0)
            chunk_size = arguments.get("chunk_size", 50000)
            
            if not file_id:
                return [types.TextContent(type="text", text="file_id is required")]
            
            try:
                # Get file metadata
                metadata = await gdrive_server.get_file_metadata(file_id)
                filename = metadata.get('name', 'unknown')
                mime_type = metadata.get('mimeType', 'application/octet-stream')
                
                # Download and process file
                content = await gdrive_server.get_file_content(file_id)
                
                if gdrive_server.file_processor.can_process(mime_type):
                    processed_content, target_format = gdrive_server.file_processor.process_file(
                        content, mime_type, filename
                    )
                    
                    # Extract requested chunk
                    end_char = start_char + chunk_size
                    chunk = processed_content[start_char:end_char]
                    
                    response = f"""File: {filename}
Chunk: characters {start_char}-{end_char} of {len(processed_content)} total
Format: {target_format}

{chunk}

[End of chunk - Use different start_char to get other sections]"""
                    
                    return [types.TextContent(type="text", text=response)]
                else:
                    return [types.TextContent(
                        type="text",
                        text=f"File '{filename}' format ({mime_type}) is not supported for chunking"
                    )]
                    
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"Error getting file chunk: {str(e)}"
                )]

        elif name == "get_document_overview":
            file_id = arguments.get("file_id")
            max_sections = arguments.get("max_sections", 10)
            
            if not file_id:
                return [types.TextContent(type="text", text="file_id is required")]
            
            try:
                # Get file metadata
                metadata = await gdrive_server.get_file_metadata(file_id)
                filename = metadata.get('name', 'unknown')
                mime_type = metadata.get('mimeType', 'application/octet-stream')
                
                # Download and process file
                content = await gdrive_server.get_file_content(file_id)
                
                if gdrive_server.file_processor.can_process(mime_type):
                    processed_content, target_format = gdrive_server.file_processor.process_file(
                        content, mime_type, filename
                    )
                    
                    # Create document overview
                    total_chars = len(processed_content)
                    
                    # Extract sections (simple approach - split by double newlines or headers)
                    sections = []
                    if total_chars > 100000:  # Only for large documents
                        chunk_size = min(20000, total_chars // max_sections)
                        for i in range(0, min(total_chars, chunk_size * max_sections), chunk_size):
                            section_text = processed_content[i:i+chunk_size]
                            # Get first few lines as section preview
                            preview = '\n'.join(section_text.split('\n')[:5])
                            sections.append({
                                'section': len(sections) + 1,
                                'char_range': f"{i}-{i+len(section_text)}",
                                'preview': preview[:200] + "..." if len(preview) > 200 else preview
                            })
                    
                    overview = f"""DOCUMENT OVERVIEW
{'='*50}
File: {filename}
Total size: {total_chars:,} characters
Format: {target_format}

FIRST 2000 CHARACTERS:
{processed_content[:2000]}...

LAST 1000 CHARACTERS:
...{processed_content[-1000:]}

SECTIONS AVAILABLE:
"""
                    
                    for section in sections:
                        overview += f"\nSection {section['section']} (chars {section['char_range']}):\n{section['preview']}\n"
                    
                    overview += f"\n\nUSAGE: Use 'get_file_chunk' with specific char ranges to analyze sections in detail."
                    
                    return [types.TextContent(type="text", text=overview)]
                else:
                    return [types.TextContent(
                        type="text",
                        text=f"File '{filename}' format ({mime_type}) is not supported for overview"
                    )]
                    
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"Error getting document overview: {str(e)}"
                )]

        else:
            raise ValueError(f"Unknown tool: {name}")

    except Exception as e:
        logger.error(f"Error in tool {name}: {str(e)}", exc_info=True)
        return [types.TextContent(
            type="text",
            text=f"Error: {str(e)}"
        )]


async def main():
    """Main function to run the MCP server"""
    import sys
    
    credentials_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    token_file = os.getenv("GOOGLE_TOKEN_FILE", "token.json")
    
    print("Google Drive MCP Server (Folder-Scoped) starting...")
    
    # Authenticate with Google Drive
    await gdrive_server.authenticate(credentials_file, token_file)
    
    # Check for --setup flag or if no folder configured
    force_setup = "--setup" in sys.argv
    
    if force_setup:
        print("\nSetup mode: Please select a Google Drive folder to work with.")
        await gdrive_server.interactive_folder_selection()
    elif gdrive_server.load_folder_config():
        print(f"Using saved folder configuration: {gdrive_server.selected_folder_id}")
    else:
        print("\nFirst time setup: Please select a Google Drive folder to work with.")
        await gdrive_server.interactive_folder_selection()
    
    print("Authentication successful! Starting MCP server...")
    
    # Run the MCP server
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="gdrive-mcp-server",
                server_version="0.2.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main())