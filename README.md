# 3D AI Pro Cam Studio (GitHub Auto-Build EXE)

কোনো `.bat` ফাইল ছাড়াই সরাসরি **GitHub Actions** দিয়ে Windows `.exe` সফটওয়্যার বিল্ড করার জন্য প্রস্তুত প্রজেক্ট।

## যেভাবে GitHub থেকে `.exe` বানাবেন
1. এই জিপের সব ফাইল আপনার GitHub রিপোজিটরিতে আপলোড করুন।
2. রিপোজিটরির **Actions** ট্যাবে যান।
3. **Build 3D AI Pro Cam Windows EXE** ওয়ার্কফ্লোটি সিলেক্ট করে **Run workflow** চাপুন (অথবা কোড পুশ করলেই অটোমেটিক চলবে)।
4. বিল্ড শেষ হলে **Artifacts** সেকশন থেকে `3D_AI_Pro_Cam-Windows-EXE` ডাউনলোড করে আনজিপ করুন।
5. ভেতরের `3D_AI_Pro_Cam.exe` ফাইলটি সরাসরি আপনার ল্যাপটপে ডাবল-ক্লিক করে চালান—কোনো Python বা `.bat` লাগবে না।

## প্রজেক্ট স্ট্রাকচার
```text
├── .github/workflows/build.yml   # GitHub Actions Windows EXE বিল্ড
├── 3D_AI_Pro_Cam.spec            # PyInstaller কনফিগারেশন
├── modules/
│   ├── __init__.py
│   ├── effects.py                # ১৬+ ক্যামেরা ইফেক্ট, ব্যাকগ্রাউন্ড, AI ও 3D মোশন
│   └── style.py                  # ডার্ক স্টুডিও থিম (QSS)
├── gallery_media/
├── captures/
├── profiles/
├── app.py                        # মূল সফটওয়্যার
├── requirements.txt
└── .gitignore
```
