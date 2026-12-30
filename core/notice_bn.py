"""Bangla text and type for the demo notices (filled only where staff have not written Bangla)."""

NOTICES = {
    "Welcome to the Jolshiri Abashon platform": ("general", "জলসিঁড়ি আবাসন প্ল্যাটফর্মে স্বাগতম",
                                                 "যাচাই করা মালিকেরা এখন প্লট, ভবন ও ফ্ল্যাট পোস্ট করতে পারবেন।"),
    "Gate 2 closed on Friday for road work": ("maintenance", "রাস্তার কাজের জন্য শুক্রবার ২ নম্বর গেট বন্ধ",
                                              "সকাল ৮টা থেকে সন্ধ্যা ৬টা পর্যন্ত ১ নম্বর গেট ব্যবহার করুন।"),
    "Lake walk lights upgraded": ("maintenance", "লেক ওয়াকের বাতি নতুন করা হয়েছে",
                                  "সন্ধ্যা ৬টা থেকে সকাল ৬টা পর্যন্ত পুরো লেক ওয়াকে এখন নতুন এলইডি বাতি জ্বলে।"),
    "Water supply maintenance on Saturday": ("maintenance", "শনিবার পানি সরবরাহ রক্ষণাবেক্ষণ",
                                             "সেক্টর ৯ থেকে ১২-এ সকাল ১০টা থেকে দুপুর ২টা পর্যন্ত পানির চাপ কম থাকবে।"),
    "Annual general meeting of plot owners": ("meeting", "প্লট মালিকদের বার্ষিক সাধারণ সভা",
                                              "মালিকদের সভা ১৫ জানুয়ারি সকাল ১০টায় কমিউনিটি হলে।"),
    "New bus route to the city": ("transport", "শহরে যাওয়ার নতুন বাস রুট",
                                  "প্রধান ফটক থেকে শহরে এখন প্রতি ৩০ মিনিটে শাটল চলে, সকাল ৭টা থেকে রাত ১০টা।"),
    "Mosquito control drive": ("health", "মশা নিধন অভিযান",
                               "এই সপ্তাহে সব সেক্টরে বিকেল ৫টা থেকে সন্ধ্যা ৭টা পর্যন্ত স্প্রে করা হবে। জানালা বন্ধ রাখুন।"),
    "Lake walk closed for repair": ("maintenance", "মেরামতের জন্য লেক ওয়াক বন্ধ",
                                    "টাইল মেরামতের জন্য লেক ওয়াকের উত্তর অংশ দুই দিন বন্ধ থাকবে।"),
}


def install():
    from .models import Notice
    n = 0
    for n_obj in Notice.objects.filter(title__in=list(NOTICES), title_bn=""):
        kind, title, body = NOTICES[n_obj.title]
        n_obj.title_bn, n_obj.body_bn = title, body
        if n_obj.kind == "general":
            n_obj.kind = kind
        n_obj.save(update_fields=["title_bn", "body_bn", "kind"])
        n += 1
    return n
