"""Comprehensive test suite for Clippers - verifies everything works."""
import asyncio
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

async def main():
    print("=" * 60)
    print("CLIPPERS COMPREHENSIVE TEST SUITE")
    print("=" * 60)
    print()
    
    tests = []
    
    # Test 1: Configuration
    print("TEST 1: Configuration & GPU Detection")
    print("-" * 60)
    result = subprocess.run([sys.executable, "dev-scripts/check_gpu.py"], capture_output=True, text=True)
    print(result.stdout)
    if "CUDA support: True" in result.stdout:
        print("✅ GPU acceleration available")
        tests.append(("GPU Detection", True))
    else:
        print("⚠️  No GPU acceleration")
        tests.append(("GPU Detection", False))
    
    # Test 2: Backend imports
    print("\nTEST 2: Backend Imports")
    print("-" * 60)
    try:
        from app.main import app
        from app.worker import start_worker
        from app.services.rendering import render_clip
        from app.services.transcription import Transcriber
        print("✅ All backend modules import successfully")
        tests.append(("Backend Imports", True))
    except Exception as e:
        print(f"❌ Import error: {e}")
        tests.append(("Backend Imports", False))
    
    # Test 3: Database connectivity
    print("\nTEST 3: Database Connectivity")
    print("-" * 60)
    try:
        import sqlite3
        con = sqlite3.connect('data/clippers.db')
        projects = con.execute('SELECT COUNT(*) FROM projects').fetchone()[0]
        clips = con.execute('SELECT COUNT(*) FROM clips').fetchone()[0]
        jobs = con.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]
        con.close()
        print(f"✅ Database accessible")
        print(f"   Projects: {projects}")
        print(f"   Clips: {clips}")
        print(f"   Jobs: {jobs}")
        tests.append(("Database", True))
    except Exception as e:
        print(f"❌ Database error: {e}")
        tests.append(("Database", False))
    
    # Test 4: FFmpeg/FFprobe
    print("\nTEST 4: FFmpeg & FFprobe")
    print("-" * 60)
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True, check=True)
        if 'ffmpeg version' in result.stdout:
            version_line = result.stdout.split('\n')[0]
            print(f"✅ {version_line}")
            has_nvenc = 'nvenc' in result.stdout.lower() or 'cuvid' in result.stdout.lower()
            if has_nvenc:
                print("✅ NVENC hardware encoder available")
            else:
                print("⚠️  NVENC not detected (will use software encoding)")
            tests.append(("FFmpeg", True))
        else:
            print("❌ FFmpeg version check failed")
            tests.append(("FFmpeg", False))
    except Exception as e:
        print(f"❌ FFmpeg not found: {e}")
        tests.append(("FFmpeg", False))
    
    # Test 5: yt-dlp
    print("\nTEST 5: yt-dlp")
    print("-" * 60)
    try:
        result = subprocess.run([sys.executable, '-m', 'yt_dlp', '--version'], capture_output=True, text=True, check=True)
        version = result.stdout.strip()
        print(f"✅ yt-dlp version: {version}")
        tests.append(("yt-dlp", True))
    except Exception as e:
        print(f"⚠️  yt-dlp not available: {e}")
        tests.append(("yt-dlp", False))
    
    # Test 6: Rendering pipeline (if projects exist)
    print("\nTEST 6: Rendering Pipeline Test")
    print("-" * 60)
    try:
        import sqlite3
        con = sqlite3.connect('data/clippers.db')
        analyzed = con.execute('SELECT COUNT(*) FROM projects WHERE status="analyzed" AND source_path IS NOT NULL').fetchone()[0]
        con.close()
        
        if analyzed > 0:
            print(f"✅ Found {analyzed} analyzed project(s) ready for testing")
            print("   Run: python dev-scripts/test_render_now.py")
            tests.append(("Analyzed Projects", True))
        else:
            print("⚠️  No analyzed projects available for render test")
            print("   Upload a video and run analysis first")
            tests.append(("Analyzed Projects", False))
    except Exception as e:
        print(f"❌ Error checking projects: {e}")
        tests.append(("Analyzed Projects", False))
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = sum(1 for _, result in tests if result)
    total = len(tests)
    
    for name, result in tests:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status:12} {name}")
    
    print("-" * 60)
    print(f"TOTAL: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed! System is ready.")
        print("\nNext steps:")
        print("  1. Start backend: cd backend && python -m uvicorn app.main:app --reload")
        print("  2. Start frontend: cd frontend && npm run dev")
        print("  3. Test render: python dev-scripts/test_render_now.py")
    else:
        print("\n⚠️  Some tests failed. Check errors above.")
    
    return passed == total

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
