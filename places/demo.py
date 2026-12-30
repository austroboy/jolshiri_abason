"""Sample places for the demo site. Positions are spread around the centre of Jolshiri and are not exact:
the estate office sets the real ones in the staff admin (Places on the map)."""
import random
from decimal import Decimal

ROWS = [
    ("mosque", "Jolshiri Central Mosque", "জলসিঁড়ি কেন্দ্রীয় মসজিদ", "", "Jumma at 1:15 pm; women's prayer area"),
    ("mosque", "Sector 3 Jame Mosque", "সেক্টর ৩ জামে মসজিদ", "", "Jumma at 1:30 pm"),
    ("mosque", "Sector 7 Jame Mosque", "সেক্টর ৭ জামে মসজিদ", "", "Quran class for children after Asr"),
    ("mosque", "Sector 9 Mosque", "সেক্টর ৯ মসজিদ", "", ""),
    ("mosque", "Sector 12 Jame Mosque", "সেক্টর ১২ জামে মসজিদ", "", "Jumma at 1:15 pm"),
    ("mosque", "Lakeside Mosque", "লেকপাড় মসজিদ", "", "Women's prayer area"),
    ("mosque", "Sector 16 Jame Mosque", "সেক্টর ১৬ জামে মসজিদ", "", ""),
    ("bank", "Trust Bank, Jolshiri branch", "ট্রাস্ট ব্যাংক, জলসিঁড়ি শাখা", "Sun to Thu, 10 am to 4 pm", ""),
    ("bank", "Sonali Bank, Jolshiri booth", "সোনালী ব্যাংক, জলসিঁড়ি বুথ", "Sun to Thu, 10 am to 4 pm", "Land tax and utility bills"),
    ("bank", "Dutch-Bangla Bank, sub-branch", "ডাচ-বাংলা ব্যাংক, উপশাখা", "Sun to Thu, 10 am to 4 pm", ""),
    ("bank", "BRAC Bank, Jolshiri branch", "ব্র্যাক ব্যাংক, জলসিঁড়ি শাখা", "Sun to Thu, 10 am to 4 pm", ""),
    ("bank", "Islami Bank, agent banking", "ইসলামী ব্যাংক, এজেন্ট ব্যাংকিং", "Sat to Thu, 10 am to 6 pm", ""),
    ("atm", "Trust Bank ATM, main gate", "ট্রাস্ট ব্যাংক এটিএম, প্রধান ফটক", "", ""),
    ("atm", "Trust Bank ATM, central market", "ট্রাস্ট ব্যাংক এটিএম, কেন্দ্রীয় মার্কেট", "", ""),
    ("atm", "DBBL ATM, Sector 7", "ডিবিবিএল এটিএম, সেক্টর ৭", "", "Takes deposits too"),
    ("atm", "BRAC Bank ATM, Sector 9", "ব্র্যাক ব্যাংক এটিএম, সেক্টর ৯", "", ""),
    ("atm", "City Bank ATM, Sector 12", "সিটি ব্যাংক এটিএম, সেক্টর ১২", "", ""),
    ("atm", "Islami Bank ATM, Sector 3", "ইসলামী ব্যাংক এটিএম, সেক্টর ৩", "", ""),
    ("atm", "Sonali Bank ATM, Sector 14", "সোনালী ব্যাংক এটিএম, সেক্টর ১৪", "", ""),
    ("atm", "Eastern Bank ATM, Sector 16", "ইস্টার্ন ব্যাংক এটিএম, সেক্টর ১৬", "", ""),
    ("hospital", "Jolshiri Medical Centre", "জলসিঁড়ি মেডিকেল সেন্টার", "", "Emergency and ambulance"),
    ("hospital", "Sector 5 Family Clinic", "সেক্টর ৫ ফ্যামিলি ক্লিনিক", "9 am to 9 pm", "Child and women's health"),
    ("pharmacy", "Lakeview Pharmacy", "লেকভিউ ফার্মেসি", "", "Home delivery"),
    ("pharmacy", "Sector 3 Pharmacy", "সেক্টর ৩ ফার্মেসি", "8 am to 11 pm", ""),
    ("pharmacy", "Sector 14 Pharmacy", "সেক্টর ১৪ ফার্মেসি", "8 am to 11 pm", ""),
    ("school", "Adamjee Public School and College", "আদমজী পাবলিক স্কুল অ্যান্ড কলেজ", "", ""),
    ("school", "Bangladesh International School and College", "বাংলাদেশ ইন্টারন্যাশনাল স্কুল অ্যান্ড কলেজ", "", ""),
    ("school", "Jolshiri Public School and College", "জলসিঁড়ি পাবলিক স্কুল অ্যান্ড কলেজ", "", ""),
    ("school", "Jolshiri Madrasa", "জলসিঁড়ি মাদ্রাসা", "", "Hifz and Nazera classes"),
    ("market", "Jolshiri Central Market", "জলসিঁড়ি কেন্দ্রীয় মার্কেট", "9 am to 10 pm", "Groceries, clothes and banks"),
    ("market", "Sector 9 Shopping Centre", "সেক্টর ৯ শপিং সেন্টার", "9 am to 10 pm", ""),
    ("market", "Kitchen market, Sector 14", "কাঁচাবাজার, সেক্টর ১৪", "6 am to 9 pm", "Fish, meat and vegetables"),
    ("police", "Police box, main gate", "পুলিশ বক্স, প্রধান ফটক", "", ""),
    ("fire", "Fire service post", "ফায়ার সার্ভিস পোস্ট", "", ""),
    ("park", "Central lake walk", "কেন্দ্রীয় লেক ওয়াক", "5 am to 10 pm", "Walking and cycling track"),
    ("park", "Children's park, Sector 7", "শিশু পার্ক, সেক্টর ৭", "7 am to 8 pm", ""),
    ("park", "Sector 12 playground", "সেক্টর ১২ খেলার মাঠ", "", ""),
    ("gate", "Main gate, 300 ft road", "প্রধান ফটক, ৩০০ ফুট সড়ক", "", "Visitor passes are checked here"),
    ("gate", "North gate", "উত্তর ফটক", "6 am to 11 pm", ""),
    ("community", "Jolshiri community hall", "জলসিঁড়ি কমিউনিটি হল", "", "Book for weddings and meetings"),
    ("community", "Sector 16 community centre", "সেক্টর ১৬ কমিউনিটি সেন্টার", "", ""),
    ("fuel", "Fuel and CNG station, 300 ft road", "ফুয়েল ও সিএনজি স্টেশন, ৩০০ ফুট সড়ক", "", ""),
    ("bus", "Shuttle stop, main gate", "শাটল স্টপ, প্রধান ফটক", "7 am to 10 pm", "Every 30 minutes to the city"),
    ("bus", "Bus stop, Sector 9", "বাস স্টপ, সেক্টর ৯", "", ""),
]
TWENTY_FOUR = {"atm", "police", "fire", "hospital"}


def install():
    from core.models import Sector

    from .models import Place
    if Place.objects.exists():
        return 0
    r = random.Random(77)
    sectors = list(Sector.objects.filter(is_active=True).order_by("order"))
    lat0, lng0 = 23.8030, 90.5006
    for i, (kind, name, bn, hours, note) in enumerate(ROWS):
        import re
        m = re.search(r"Sector (\d+)", name)
        sector = next((s for s in sectors if m and s.order == int(m.group(1))), None)
        if sector is None and sectors and kind not in ("gate", "fuel"):
            sector = r.choice(sectors)
        Place.objects.create(
            kind=kind, name=name, name_bn=bn, sector=sector, hours=hours, note=note,
            open_24h=kind in TWENTY_FOUR or (kind == "pharmacy" and not hours),
            lat=Decimal(f"{lat0 + r.uniform(-0.011, 0.011):.6f}"), lng=Decimal(f"{lng0 + r.uniform(-0.013, 0.013):.6f}"),
            address=f"Road {r.randint(1, 30)}" + (f", {sector.name}" if sector else ", Jolshiri Abashon"), order=i)
    return len(ROWS)
