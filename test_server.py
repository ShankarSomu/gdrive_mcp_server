#!/usr/bin/env python3
"""
Test Script for Google Drive MCP Server
Tests functionality step by step without MCP protocol
"""

import asyncio
import json
from gdrive_mcp_server import GoogleDriveMCPServer

async def test_server_functionality():
    """Test server functionality step by step"""
    
    print("🚀 TESTING GOOGLE DRIVE MCP SERVER")
    print("=" * 50)
    
    # Initialize server
    server = GoogleDriveMCPServer()
    
    try:
        # Step 1: Authentication
        print("\n1️⃣ TESTING AUTHENTICATION")
        print("-" * 30)
        await server.authenticate("credentials.json", "token.json")
        print("✅ Authentication successful")
        
        # Step 2: Load folder configuration
        print("\n2️⃣ TESTING FOLDER CONFIGURATION")
        print("-" * 30)
        config_loaded = server.load_folder_config()
        if config_loaded:
            print(f"✅ Folder config loaded: {server.selected_folder_id}")
        else:
            print("❌ No folder config found")
            return
        
        # Step 3: List files in folder
        print("\n3️⃣ TESTING FILE LISTING")
        print("-" * 30)
        files = await server.list_files()
        print(f"✅ Found {len(files)} files:")
        
        for i, file in enumerate(files[:5], 1):  # Show first 5 files
            print(f"   {i}. {file['name']} ({file['mimeType']})")
            print(f"      ID: {file['id']}")
            print(f"      Size: {file.get('size', 'N/A')} bytes")
        
        if not files:
            print("❌ No files found in folder")
            return
        
        # Step 4: Test file processing capabilities
        print("\n4️⃣ TESTING FILE PROCESSING")
        print("-" * 30)
        
        for file in files[:3]:  # Test first 3 files
            file_id = file['id']
            filename = file['name']
            mime_type = file['mimeType']
            
            print(f"\n📄 Testing file: {filename}")
            print(f"   MIME type: {mime_type}")
            
            # Check if file can be processed
            can_process = server.file_processor.can_process(mime_type)
            target_format = server.file_processor.get_target_format(mime_type)
            
            print(f"   Can process: {'✅ YES' if can_process else '❌ NO'}")
            print(f"   Target format: {target_format}")
            
            if can_process:
                try:
                    # Download and process file
                    print("   📥 Downloading file...")
                    content = await server.get_file_content(file_id)
                    print(f"   ✅ Downloaded {len(content)} bytes")
                    
                    print("   🔄 Processing file...")
                    processed_content, processed_format = server.file_processor.process_file(
                        content, mime_type, filename
                    )
                    
                    # Show preview of processed content
                    preview_length = 200
                    if len(processed_content) > preview_length:
                        preview = processed_content[:preview_length] + "..."
                    else:
                        preview = processed_content
                    
                    print(f"   ✅ Processed to {processed_format}")
                    print(f"   📝 Content preview ({len(processed_content)} chars):")
                    print(f"   {preview}")
                    
                except Exception as e:
                    print(f"   ❌ Error processing file: {str(e)}")
            else:
                print("   ⏭️  Skipping - unsupported format")
            
            print()
        
        # Step 5: Test specific file types
        print("\n5️⃣ TESTING SPECIFIC FILE TYPES")
        print("-" * 30)
        
        file_types = {
            'PDF': 'application/pdf',
            'Word': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'Excel': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'Text': 'text/plain',
            'CSV': 'text/csv'
        }
        
        for file_type, mime_type in file_types.items():
            matching_files = [f for f in files if f['mimeType'] == mime_type]
            if matching_files:
                print(f"   {file_type}: ✅ Found {len(matching_files)} file(s)")
                # Test first matching file
                test_file = matching_files[0]
                print(f"      Testing: {test_file['name']}")
                try:
                    content = await server.get_file_content(test_file['id'])
                    processed, format_type = server.file_processor.process_file(
                        content, mime_type, test_file['name']
                    )
                    print(f"      ✅ Successfully converted to {format_type}")
                    print(f"      📊 Output size: {len(processed)} characters")
                except Exception as e:
                    print(f"      ❌ Error: {str(e)}")
            else:
                print(f"   {file_type}: ⚪ No files found")
        
        print("\n🎉 TEST COMPLETED SUCCESSFULLY!")
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {str(e)}")
        import traceback
        traceback.print_exc()

async def test_file_by_id():
    """Test specific file by ID"""
    
    file_id = input("\nEnter file ID to test (or press Enter to skip): ").strip()
    if not file_id:
        return
    
    print(f"\n🔍 TESTING SPECIFIC FILE: {file_id}")
    print("-" * 40)
    
    server = GoogleDriveMCPServer()
    
    try:
        await server.authenticate("credentials.json", "token.json")
        server.load_folder_config()
        
        # Get file metadata
        metadata = await server.get_file_metadata(file_id)
        filename = metadata['name']
        mime_type = metadata['mimeType']
        size = metadata.get('size', 'Unknown')
        
        print(f"📄 File: {filename}")
        print(f"🏷️  Type: {mime_type}")
        print(f"📏 Size: {size} bytes")
        
        # Test processing
        can_process = server.file_processor.can_process(mime_type)
        print(f"🔄 Can process: {'✅ YES' if can_process else '❌ NO'}")
        
        if can_process:
            content = await server.get_file_content(file_id)
            processed, target_format = server.file_processor.process_file(
                content, mime_type, filename
            )
            
            print(f"✅ Processed to: {target_format}")
            print(f"📝 Content length: {len(processed)} characters")
            print(f"📖 Preview:\n{processed[:500]}...")
            
            # Save to file for inspection
            output_file = f"test_output_{filename}.txt"
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(processed)
            print(f"💾 Full content saved to: {output_file}")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")

if __name__ == "__main__":
    print("Google Drive MCP Server Test Suite")
    print("Choose test mode:")
    print("1. Full functionality test")
    print("2. Test specific file by ID")
    
    choice = input("Enter choice (1 or 2): ").strip()
    
    if choice == "1":
        asyncio.run(test_server_functionality())
    elif choice == "2":
        asyncio.run(test_file_by_id())
    else:
        print("Invalid choice")