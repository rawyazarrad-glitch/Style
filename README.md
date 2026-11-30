# /style — إفكتات فيديو بالعربي والإنجليزي داخل Claude

10 إفكتات للـ Reels وTikTok وShorts، تكتبهم بالعربي ولا بالإنجليزي، وتعملهم داخل Claude Code بجملة وحدة. حطّ الفيديو متاعك، اكتب `/style` واسم الإفكت، وهذاكا الكل.

**10 video effects for Reels, TikTok and Shorts, in Arabic or English, made inside Claude Code.** Drop your video into Claude, type `/style` and the effect name. That's the whole edit.

---

## التركيب (مرة وحدة) · Install (once)

حلّ الـ Terminal (ولا الـ terminal اللي داخل Claude Code) وحطّ:

```bash
git clone https://github.com/rawyazarrad-glitch/style ~/.claude/skills/style
```

على Windows (PowerShell) استعمل `$HOME\.claude\skills\style`. ومن بعد سكّر Claude Code وحلّو من جديد.

> ما تعرفش كيفاش؟ حلّ Claude Code واكتبلو:
> **"Install the skill from github.com/rawyazarrad-glitch/style into ~/.claude/skills/style"**
> وهو يركّبها وحدو.

أول مرة تستعملها، Claude يحضّر روحو وحدو (دقيقتين تقريباً): يركّب `ffmpeg` وPython كان موش موجودين، وينزّل الخطوط والنماذج المجانية من مصادرها الرسمية.

## الاستعمال · Use it

1. حلّ Claude Code.
2. جرّ الفيديو متاعك للشات.
3. اكتب الإفكت اللي تحب:

```
/style غلاف من 2 لـ 5 ثواني، الكلمة SOCIAL
/style نيون كي نقول "سوشيال"
/style عدّاد تحت وجهي، من 0 لـ 1.2M، والملاحظة "في 30 يوم!"
/style شطب الكلمة Boring وتكتب فوقها Viral! بالروز
/style zoom from 4 to 7.5 seconds, Followers 197K and Views 672K
```

Claude يثبّت في صور أوّلاً، يصلّح أي حاجة تغطّي وجهك، ومن بعد يعطيك `video_style.mp4` حذا الفيديو الأصلي. الصوت يبقى كيف ما هو.

تنجم تجمع برشا إفكتات في مرة وحدة: *"عنوان في الأول، غلاف من 3 لـ 5، ومن بعد كولاج على كلمة ترند."*

## الإفكتات · The effects

| # | بالعربي | English | شنوّة يعمل |
|---|---|---|---|
| 1 | `عنوان` | `headline` | بطاقة تهبط من فوق بعنوان، وكلمة في مربّع ملوّن تلمع |
| 2 | `غلاف` | `cover` | تولّي غلاف مجلة فخمة، والاسم بالذهبي ورا راسك |
| 3 | `نيون` | `neon` | الضو يطفى وكلمة بالنيون تشعل ورا راسك |
| 4 | `زجاج` | `glass` | بطاقات زجاج تعمّر الشاشة: متابعين، بروفايل، مشاهدات، ميني ريل |
| 5 | `جرايد` | `news` | صفحات جرايد تتبدّل ورا راسك والكلمة متاعك ثابتة في مربّع أحمر |
| 6 | `زوم` | `zoom` | الكاميرا تدخل للكوين وتطلع بطاقة فيها رسم بياني، مرتين |
| 7 | `مدار` | `orbit` | لقطات منك تدور حوالين راسك كيف الحلقة |
| 8 | `عدّاد` | `counter` | بطاقة زجاج تحت ذقنك، الرقم يعدّ والخط يطلع، وسهم بالماركر |
| 9 | `شطب` | `strike` | كلمة ضخمة ورا راسك تتشطب بالماركر، وتطلع كلمة جديدة |
| 10 | `كولاج` | `collage` | أبيض وأسود، كلمة ضخمة ملوّنة، وثلاث سطور تنزل بقوّة |
| + | `كومنت` | `comment` | بطاقة الآخر: "اكتبولي «…» في الكومنت" |
| + | `ستوديو` | `studio` | شاشة والأمر يتكتب وحدو، بين ستايل وستايل |

**الألوان:** روز، موف، أصفر، أخضر، أزرق، أحمر، ذهبي، أبيض. *(pink, purple, yellow, green, blue, red, gold, white)*

## نصايح · Tips
- فيديو عمودي ووجهك في الكادر يعطي أحسن نتيجة.
- قول التوقيت بالكلام ("كي نقول ترند")، وClaude يلقى الثانية بالضبط.
- حطّ الأرقام الحقيقية متاعك (متابعين، مشاهدات) في العدّاد والزجاج والزوم.
- للمدار، تنجم تعطي Claude ملف فيه screenshots متاع الريلز متاعك.
- الصوت والموسيقى زيدهم في CapCut.
- Claude يعمل draft، وإنت توافق. تفرّج في الفيديو قبل ما تنشر.

## Credits
Face detection: [OpenCV YuNet](https://github.com/opencv/opencv_zoo) (MIT). Person cut-out: [MediaPipe Selfie Segmenter](https://ai.google.dev/edge/mediapipe/solutions/vision/image_segmenter) (Apache 2.0). Fonts: Cairo, Amiri, Reem Kufi, Aref Ruqaa, Inter, Playfair Display, Anton (SIL OFL) and Permanent Marker (Apache 2.0), from Google Fonts; licences in `fonts/` and `models/`.

## الرخصة · Licence

**مجانية، أما ممنوع تتباع وممنوع تتعاود تتعطى.** *(Free to use, no resale, no redistribution.)*

- ✅ تستعملها مجاناً، تعمل بيها محتوى لروحك، وتخدم بيها لناس أخرى (clients، براندات) حتى بفلوس.
- ✅ الفيديوهات اللي تعملها ملكك.
- ❌ ممنوع تبيعها، ولا تعاود تنشرها ولا تعطيها لناس أخرى (zip، Drive، كورس، باك، تطبيق…).
- 🔗 تحب تعطيها لحد؟ ابعثلو الرابط هذا: https://github.com/rawyazarrad-glitch/style

النص الكامل في [`LICENSE`](LICENSE). الخطوط والنماذج عندهم رخصهم متاعهم (`fonts/` و`models/`).
