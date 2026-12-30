"""What Jolshiri One knows about the platform, in English and Bangla.

Each topic has keywords in English, Bangla and Banglish (Bangla written in English letters). The same topics are
given to Gemini as reference, and are used on their own when Gemini is busy or not set up.
Fees, plans, documents and FAQs are read live from the database, so admins never edit this file for a price change.
"""

TOPICS = [
    dict(key="about", roles=None,
         kw=["about", "platform", "jolshiri", "jolshiri one", "ki eta", "eta ki", "কি এটা", "এটা কী", "প্ল্যাটফর্ম",
             "জলসিঁড়ি", "website", "site ta", "kaj ki"],
         en="Jolshiri Abashon digital platform brings the housing project online in one place: owners post plots, buildings and "
            "flats; visitors search, message owners and book furnished stays by the night; developers bid on construction, "
            "joint venture and interior tenders; licensed shops take service requests. Every member is verified and every "
            "payment goes through SSLCommerz.",
         bn="জলসিঁড়ি আবাসন ডিজিটাল প্ল্যাটফর্মে এক জায়গায় সব: মালিকেরা প্লট, ভবন ও ফ্ল্যাট পোস্ট করেন; ভিজিটর খোঁজেন, মালিকের সাথে "
            "মেসেজ করেন ও রাত হিসেবে সাজানো ফ্ল্যাট বুক করেন; ডেভেলপাররা নির্মাণ, জয়েন্ট ভেঞ্চার ও ইন্টেরিয়র টেন্ডারে বিড করেন; "
            "লাইসেন্সধারী দোকান সার্ভিস অনুরোধ নেয়। প্রত্যেক সদস্য যাচাই করা, আর সব পেমেন্ট SSLCommerz দিয়ে।",
         links=[("How it works", "কীভাবে কাজ করে", "/how-it-works/"), ("Fees", "ফি", "/payments/fees/")]),
    dict(key="register", roles=None,
         kw=["register", "registration", "sign up", "signup", "account khol", "account open", "create account", "join",
             "nibondhon", "নিবন্ধন", "রেজিস্ট্রেশন", "অ্যাকাউন্ট খুল", "একাউন্ট খুল", "kivabe account", "kibhabe account",
             "member hobo", "সদস্য হব"],
         en="To register: open Register, choose the account type (owner, visitor, developer or service shop), give your name, "
            "email and mobile, and confirm both with the codes we send. Then pay the registration fee through SSLCommerz "
            "(card, bKash, Nagad or bank) and upload the papers asked for your type. An officer checks them, usually within "
            "two working days, and your account opens.",
         bn="নিবন্ধন করতে: Register খুলুন, অ্যাকাউন্টের ধরন বাছুন (মালিক, ভিজিটর, ডেভেলপার বা সার্ভিস দোকান), নাম, ইমেইল ও মোবাইল দিন "
            "এবং পাঠানো কোড দিয়ে দুটোই নিশ্চিত করুন। তারপর SSLCommerz দিয়ে (কার্ড, বিকাশ, নগদ বা ব্যাংক) নিবন্ধন ফি দিন এবং আপনার "
            "ধরনের কাগজপত্র আপলোড করুন। একজন অফিসার সাধারণত দুই কর্মদিবসের মধ্যে যাচাই করেন, তারপর অ্যাকাউন্ট চালু হয়।",
         links=[("Register", "নিবন্ধন", "/accounts/register/"), ("Fees", "ফি", "/payments/fees/")]),
    dict(key="multi", roles=None,
         kw=["two account", "multiple account", "same email", "one email", "ek email", "same mail", "duita account",
             "dui account", "একই ইমেইল", "দুটি অ্যাকাউন্ট", "দুইটা অ্যাকাউন্ট", "switch account", "account change", "অ্যাকাউন্ট বদল"],
         en="One email can hold several accounts, but only one of each type: for example an owner and a visitor account "
            "together. Each has its own fee, papers and dashboard. Switch between them from the profile menu at the top.",
         bn="একটি ইমেইলে একাধিক অ্যাকাউন্ট রাখা যায়, তবে প্রতিটি ধরনের একটি করে: যেমন একসাথে একটি মালিক ও একটি ভিজিটর অ্যাকাউন্ট। "
            "প্রতিটির আলাদা ফি, কাগজ ও ড্যাশবোর্ড। উপরের প্রোফাইল মেনু থেকে অ্যাকাউন্ট বদলান।",
         links=[("Your accounts", "আপনার অ্যাকাউন্ট", "/accounts/profiles/")]),
    dict(key="fees", roles=None,
         kw=["fee", "fees", "cost", "charge", "price of registration", "koto taka", "koto tk", "fi koto", "fee koto", "ফি",
             "কত টাকা", "খরচ", "renew", "renewal", "nobayon", "নবায়ন", "validity", "meyad", "মেয়াদ", "expire", "sesh hole"],
         en="Fees are set by the Authority for each account type and are shown live on the Fees page (current figures are "
            "below). Each registration lasts for its validity period; you get reminders before it ends and a short grace "
            "period after. Renew from your dashboard; after the grace period the account pauses until you pay.",
         bn="প্রতিটি অ্যাকাউন্টের ধরনের ফি কর্তৃপক্ষ ঠিক করে এবং ফি পাতায় সবসময় হালনাগাদ থাকে (বর্তমান হিসাব নিচে)। প্রতিটি নিবন্ধনের "
            "নির্দিষ্ট মেয়াদ থাকে; শেষ হওয়ার আগে মনে করিয়ে দেওয়া হয় এবং পরে কিছুদিন অতিরিক্ত সময় থাকে। ড্যাশবোর্ড থেকে নবায়ন করুন; "
            "অতিরিক্ত সময় পার হলে টাকা না দেওয়া পর্যন্ত অ্যাকাউন্ট বন্ধ থাকে।",
         links=[("Fees", "ফি", "/payments/fees/"), ("Payment history", "পেমেন্টের ইতিহাস", "/payments/history/")]),
    dict(key="payment", roles=None,
         kw=["payment", "pay", "sslcommerz", "bkash", "nagad", "card", "taka dibo", "taka deya", "পেমেন্ট", "টাকা দেব",
             "বিকাশ", "নগদ", "কার্ড", "receipt", "রসিদ", "refund", "ferot", "ফেরত", "payment fail", "taka kete"],
         en="All payments go through SSLCommerz: Visa, Mastercard, bKash, Nagad, Rocket and internet banking. Card details "
            "never reach this site. After paying you get a receipt in Payment history. If money was taken but the page "
            "failed, open the payment result and press Check again; it is confirmed with SSLCommerz automatically. "
            "Refunds follow the refund policy and go back to the same method.",
         bn="সব পেমেন্ট SSLCommerz দিয়ে: ভিসা, মাস্টারকার্ড, বিকাশ, নগদ, রকেট ও ইন্টারনেট ব্যাংকিং। কার্ডের তথ্য কখনো এই সাইটে আসে না। "
            "পেমেন্টের পর পেমেন্টের ইতিহাসে রসিদ পাবেন। টাকা কেটে গেছে কিন্তু পাতা ব্যর্থ দেখালে পেমেন্টের ফলাফল খুলে আবার যাচাই চাপুন; "
            "SSLCommerz-এর সাথে নিজে থেকে মিলিয়ে নেওয়া হয়। ফেরত রিফান্ড নীতি অনুযায়ী একই মাধ্যমে যায়।",
         links=[("Payment history", "পেমেন্টের ইতিহাস", "/payments/history/"), ("Refund policy", "রিফান্ড নীতি", "/p/refund-policy/")]),
    dict(key="verify", roles=None,
         kw=["verify", "verification", "document", "documents", "papers", "nid", "passport", "trade licence", "trade license",
             "kagoj", "kagojpotro", "কাগজ", "যাচাই", "ডকুমেন্ট", "এনআইডি", "approve", "approval", "koto din lagbe", "কত দিন",
             "pending", "review"],
         en="After paying, upload the papers for your account type (list below). An officer checks them, usually within two "
            "working days. If something is missing you get a note saying exactly what to add; nothing else is needed from you.",
         bn="ফি দেওয়ার পর আপনার অ্যাকাউন্টের ধরনের কাগজ আপলোড করুন (তালিকা নিচে)। একজন অফিসার সাধারণত দুই কর্মদিবসে যাচাই করেন। "
            "কিছু বাকি থাকলে ঠিক কী দিতে হবে তা জানিয়ে নোট পাবেন।",
         links=[("Your papers", "আপনার কাগজপত্র", "/verification/")]),
    dict(key="post", roles=["owner"],
         kw=["post", "list my", "sell my", "add property", "new listing", "bikri", "bechbo", "বিক্রি", "পোস্ট", "লিস্ট",
             "plot dibo", "flat dibo", "property dibo", "photo", "chobi", "ছবি", "edit listing"],
         en="Owners post from Post property: choose plot, building or flat, fill in the details and price, add clear photos "
            "and upload the allotment or ownership paper. An officer reviews it and it goes live, usually within a day. "
            "Your exact road and plot number are shown only to verified members. Edit or pause it any time from My properties.",
         bn="মালিকেরা প্রপার্টি পোস্ট থেকে পোস্ট করেন: প্লট, ভবন বা ফ্ল্যাট বাছুন, বিবরণ ও দাম দিন, পরিষ্কার ছবি দিন এবং বরাদ্দপত্র বা "
            "মালিকানার কাগজ আপলোড করুন। অফিসার পর্যালোচনা করলে সাধারণত এক দিনের মধ্যে চালু হয়। সঠিক রাস্তা ও প্লট নম্বর শুধু যাচাই করা "
            "সদস্যরা দেখেন। আমার প্রপার্টি থেকে যেকোনো সময় এডিট বা বিরতি দিন।",
         links=[("Post property", "প্রপার্টি পোস্ট", "/property/new/"), ("My properties", "আমার প্রপার্টি", "/property/mine/")]),
    dict(key="search", roles=None,
         kw=["search", "find", "khuj", "khoj", "খুঁজ", "plot", "flat", "building", "apartment", "bari", "basa", "বাড়ি", "প্লট",
             "ফ্ল্যাট", "ভবন", "buy", "kinbo", "কিনব", "sector", "সেক্টর", "katha", "কাঠা", "save", "compare", "alert"],
         en="Search plots, buildings and flats by sector, type, size and budget on the Properties page. Save a listing with "
            "the heart, compare up to four side by side, and save a search to get an alert when a new match is posted. "
            "Verified members see the full details and can message the owner.",
         bn="প্রপার্টি পাতায় সেক্টর, ধরন, আয়তন ও বাজেট দিয়ে প্লট, ভবন ও ফ্ল্যাট খুঁজুন। হার্ট চেপে সংরক্ষণ করুন, চারটি পর্যন্ত পাশাপাশি "
            "তুলনা করুন, আর সার্চ সংরক্ষণ করলে নতুন মিল পোস্ট হলে জানানো হবে। যাচাই করা সদস্যরা পুরো বিবরণ দেখেন ও মালিককে মেসেজ করতে পারেন।",
         links=[("Properties", "প্রপার্টি", "/property/"), ("Saved", "সংরক্ষিত", "/property/saved/")]),
    dict(key="rent", roles=None,
         kw=["rent", "bhara", "vara", "ভাড়া", "to-let", "tolet", "tenant", "bhaatia", "ভাড়াটিয়া", "monthly", "মাসিক"],
         en="Owners can offer a flat for rent: tick For rent when posting and give the monthly rent (a flat can be for sale "
            "and for rent at once). Renters open Properties and choose the Rent tab, then message the owner or ask for a visit. "
            "Short nightly stays are separate, under Stays.",
         bn="মালিকেরা ফ্ল্যাট ভাড়া দিতে পারেন: পোস্ট করার সময় ভাড়ার জন্য টিক দিন ও মাসিক ভাড়া লিখুন (একই ফ্ল্যাট বিক্রি ও ভাড়া দুটোর "
            "জন্যই দেওয়া যায়)। ভাড়াটিয়ারা প্রপার্টি পাতায় ভাড়া ট্যাব বেছে নিন, তারপর মালিককে মেসেজ করুন বা দেখার সময় চান। "
            "রাত হিসেবে থাকার জায়গা আলাদা, স্টে পাতায়।",
         links=[("Flats for rent", "ভাড়ার ফ্ল্যাট", "/property/?purpose=rent"), ("Post property", "প্রপার্টি পোস্ট", "/property/new/")]),
    dict(key="wanted", roles=None,
         kw=["buyer request", "wanted", "ki chai", "কী চাই", "chai", "চাই", "looking for", "khujchi", "খুঁজছি", "request", "requirement",
             "post what"],
         en="Can't find what you want? Post a buyer request under Buyer requests: say buy or rent, the type, sector, size and "
            "budget. Owners with a match message you here, and your phone number stays private. Requests stay open for 60 days "
            "and you can close one when you have found a place.",
         bn="যা চান খুঁজে পাচ্ছেন না? বায়ার রিকোয়েস্টে একটি পোস্ট দিন: কিনবেন না ভাড়া নেবেন, ধরন, সেক্টর, আয়তন ও বাজেট লিখুন। "
            "মিল থাকলে মালিকেরা এখানেই আপনাকে মেসেজ করবেন, আপনার ফোন নম্বর গোপন থাকে। পোস্ট ৬০ দিন খোলা থাকে, জায়গা পেলে বন্ধ করে দিন।",
         links=[("Buyer requests", "বায়ার রিকোয়েস্ট", "/property/wanted/"), ("Post a request", "রিকোয়েস্ট দিন", "/property/wanted/new/")]),
    dict(key="tools", roles=None,
         kw=["katha", "কাঠা", "sq ft", "square feet", "sqft", "decimal", "shotangsho", "শতাংশ", "bigha", "বিঘা", "acre", "convert",
             "emi", "loan", "লোন", "ঋণ", "installment", "kisti", "কিস্তি", "calculator", "হিসাব"],
         en="Land measures: 1 katha = 720 sq ft, 1 decimal (shotangsho) = 435.6 sq ft, 1 bigha = 20 katha = 14,400 sq ft, "
            "1 acre = 100 decimal. The Calculators page converts any of these and estimates a home-loan monthly payment (EMI) "
            "from price, down payment, interest and years. It is an estimate; the bank decides the real figure.",
         bn="জমির মাপ: ১ কাঠা = ৭২০ বর্গফুট, ১ শতাংশ = ৪৩৫.৬ বর্গফুট, ১ বিঘা = ২০ কাঠা = ১৪,৪০০ বর্গফুট, ১ একর = ১০০ শতাংশ। "
            "ক্যালকুলেটর পাতায় এগুলো রূপান্তর করা যায়, আর দাম, ডাউন পেমেন্ট, সুদ ও বছর দিয়ে হোম লোনের মাসিক কিস্তি (EMI) আন্দাজ করা যায়। "
            "এটি আনুমানিক; আসল হিসাব ব্যাংক ঠিক করে।",
         links=[("Calculators", "ক্যালকুলেটর", "/tools/")]),
    dict(key="legal", roles=None,
         kw=["namjari", "নামজারি", "mutation", "registration", "রেজিস্ট্রেশন", "dolil", "দলিল", "deed", "power of attorney",
             "আমমোক্তার", "legal", "আইনি", "papers", "kagoj", "কাগজ", "khatian", "খতিয়ান", "bayna", "বায়না", "safe", "fraud", "প্রতারণা"],
         en="Before paying, check the allotment letter, mutation (namjari) and tax receipts against the owner's NID, confirm the "
            "plot with the estate office, and never pay cash to a middleman. After agreeing a price: sale agreement, Authority "
            "permission if needed, deed registration, then mutation. Our Property guide explains each step; it is general "
            "information, so confirm with the estate office and a lawyer.",
         bn="টাকা দেওয়ার আগে বরাদ্দপত্র, নামজারি ও খাজনার রসিদ মালিকের এনআইডির সাথে মিলিয়ে নিন, এস্টেট অফিসে প্লটটি নিশ্চিত করুন, আর "
            "দালালকে নগদ টাকা দেবেন না। দাম ঠিক হলে: বায়নানামা, দরকার হলে কর্তৃপক্ষের অনুমতি, দলিল রেজিস্ট্রেশন, তারপর নামজারি। "
            "আমাদের প্রপার্টি গাইডে প্রতিটি ধাপ আছে; এটি সাধারণ তথ্য, তাই এস্টেট অফিস ও আইনজীবীর সাথে নিশ্চিত হোন।",
         links=[("Property guide", "প্রপার্টি গাইড", "/tools/"), ("Buying safely", "নিরাপদে কেনা", "/p/guide-buying-safely/")]),
    dict(key="services_all", roles=None,
         kw=["tutor", "tuition", "tution", "teacher", "shikkhok", "শিক্ষক", "টিউটর", "quran", "কুরআন", "hujur", "huzur", "হুজুর", "hifz",
             "arabic", "bua", "বুয়া", "maid", "cook", "nanny", "nurse", "নার্স", "driver", "ড্রাইভার", "parlour", "tailor",
             "catering", "lawyer", "architect", "internet", "service group", "ki ki service", "কী কী সার্ভিস"],
         en="The Services page has 16 colour-coded groups: tuition and learning, Quran and Islamic learning, household help "
            "(bua, cook, nanny, elderly care, driver), security and staffing, health at home, electrical, plumbing, appliances, "
            "building work, home care, IT and internet, beauty and tailoring, events and food, car and transport, professional "
            "help and building management. Filter by sector, by shops, agencies or individuals, or ask for a female provider. "
            "Hiring works like any service request: send a request, get quotes, choose one.",
         bn="সার্ভিস পাতায় ১৬টি আলাদা রঙের গ্রুপ আছে: টিউশন ও শিক্ষা, কুরআন ও ইসলামি শিক্ষা, গৃহস্থালি সাহায্য (বুয়া, রাঁধুনি, আয়া, "
            "বয়স্ক সেবা, ড্রাইভার), নিরাপত্তা ও কর্মী, বাসায় স্বাস্থ্যসেবা, ইলেকট্রিক, প্লাম্বিং, যন্ত্রপাতি, নির্মাণকাজ, ঘরের যত্ন, "
            "আইটি ও ইন্টারনেট, বিউটি ও দর্জি, অনুষ্ঠান ও খাবার, গাড়ি ও পরিবহন, পেশাদার সহায়তা এবং ভবন ব্যবস্থাপনা। সেক্টর, দোকান, "
            "এজেন্সি বা ব্যক্তি দিয়ে ছাঁকুন, চাইলে শুধু মহিলা সেবাদাতা দেখুন। ভাড়া করা অন্য সার্ভিসের মতোই: রিকোয়েস্ট পাঠান, "
            "কোটেশন নিন, একজন বেছে নিন।",
         links=[("Services", "সার্ভিস", "/services/")]),
    dict(key="provider_join", roles=None,
         kw=["tuition korabo", "tution", "tusion", "tuision", "tiusan", "tuition", "tutor hobo", "teach", "porabo", "porate",
             "poraite", "porai", "পড়াব", "পড়াতে", "টিউশন", "শিক্ষক হব", "offer service", "service dibo", "service dite",
             "সার্ভিস দেব", "register as tutor", "tutor account", "account korbo", "account khulbo", "individual", "agency",
             "provider", "join as", "kaj dite", "kaj korte chai", "hujur hisebe", "bua hisebe"],
         en="To offer a service, add a Service provider account and choose what you are: a shop, a company or agency, or an "
            "individual such as a tutor, Quran teacher, helper or nurse. Individuals need only their NID (a certificate or "
            "reference helps); shops and agencies also give a trade licence. Pay the registration fee, add your services and "
            "prices, and residents can hire you.",
         bn="সার্ভিস দিতে একটি সার্ভিস প্রোভাইডার অ্যাকাউন্ট খুলুন এবং বেছে নিন আপনি কী: দোকান, কোম্পানি বা এজেন্সি, অথবা ব্যক্তি "
            "যেমন টিউটর, কুরআন শিক্ষক, গৃহকর্মী বা নার্স। ব্যক্তির শুধু এনআইডি লাগে (সার্টিফিকেট বা রেফারেন্স দিলে ভালো); দোকান ও "
            "এজেন্সির ট্রেড লাইসেন্সও লাগে। রেজিস্ট্রেশন ফি দিন, সার্ভিস ও দাম যোগ করুন, তারপর বাসিন্দারা আপনাকে ভাড়া করতে পারবেন।",
         links=[("Register", "রেজিস্টার", "/accounts/register/?type=service")]),
    dict(key="staffing", roles=None,
         kw=["darwan", "daroan", "দারোয়ান", "guard", "security", "নিরাপত্তা", "prohori", "প্রহরী", "agency", "এজেন্সি",
             "staff", "supply", "lift operator", "caretaker", "কেয়ারটেকার"],
         en="Darwans and other staff come through the Staff supply board. Security and staffing agencies post how many trained "
            "people they have, the shift, training and monthly pay. A building or family posts a need, for example 2 night "
            "guards, and agencies reply by message. Meet the people and check their papers before you sign with the agency.",
         bn="দারোয়ান ও অন্যান্য কর্মী পাওয়া যায় স্টাফ সাপ্লাই বোর্ডে। নিরাপত্তা ও স্টাফিং এজেন্সিগুলো জানায় কতজন প্রশিক্ষিত লোক "
            "আছে, কোন শিফট, কী প্রশিক্ষণ ও মাসিক বেতন। ভবন বা পরিবার দরকার পোস্ট করে, যেমন রাতের জন্য ২ জন গার্ড, আর এজেন্সিগুলো "
            "মেসেজে উত্তর দেয়। এজেন্সির সাথে চুক্তির আগে লোকদের সাথে দেখা করুন ও কাগজ যাচাই করুন।",
         links=[("Staff supply board", "স্টাফ সাপ্লাই বোর্ড", "/services/staff/")]),
    dict(key="places", roles=None,
         kw=["mosque", "masjid", "mosjid", "মসজিদ", "atm", "এটিএম", "bank kothay", "pharmacy", "ফার্মেসি", "hospital",
             "map", "ম্যাপ", "kothay", "কোথায়", "direction", "rasta", "রাস্তা", "navigate"],
         en="The Map of Jolshiri shows mosques, bank branches, ATM booths, hospitals, pharmacies, schools, markets, police, "
            "parks, gates, fuel and bus stops. Tap a type to filter, tap Nearest to me to sort by distance, and Directions opens "
            "Google Maps from where you are.",
         bn="জলসিঁড়ির ম্যাপে মসজিদ, ব্যাংক শাখা, এটিএম বুথ, হাসপাতাল, ফার্মেসি, স্কুল, মার্কেট, পুলিশ, পার্ক, গেট, ফুয়েল ও বাস স্টপ "
            "দেখা যায়। ধরন বেছে ছাঁকুন, আমার কাছে চাপলে দূরত্ব অনুযায়ী সাজাবে, আর দিকনির্দেশনা চাপলে আপনার জায়গা থেকে Google Maps খুলবে।",
         links=[("Map", "ম্যাপ", "/map/")]),
    dict(key="messages", roles=None,
         kw=["message", "chat", "inbox", "contact owner", "jogajog", "যোগাযোগ", "মেসেজ", "চ্যাট", "call", "phone number",
             "number dao", "kotha bolbo", "কথা বল"],
         en="Paid, verified members can message each other from a listing, stay, tender or shop page. Messages are text, "
            "photos and files; there are no audio or video calls. Phone numbers stay private until you choose to share. "
            "Report a chat if someone misbehaves.",
         bn="ফি দেওয়া, যাচাই করা সদস্যরা প্রপার্টি, স্টে, টেন্ডার বা দোকানের পাতা থেকে একে অপরকে মেসেজ করতে পারেন। লেখা, ছবি ও ফাইল "
            "পাঠানো যায়; অডিও বা ভিডিও কল নেই। আপনি না চাইলে ফোন নম্বর গোপন থাকে। কেউ খারাপ আচরণ করলে চ্যাট রিপোর্ট করুন।",
         links=[("Messages", "মেসেজ", "/messages/")]),
    dict(key="stay_book", roles=None,
         kw=["stay", "book", "booking", "night", "hotel", "guest house", "rent for", "short stay", "thakbo", "thaka", "থাকব",
             "থাকা", "বুক", "রাত", "airbnb", "check in", "checkin", "check-in", "cancel", "batil", "বাতিল", "deposit"],
         en="Furnished flats are booked by the night on the Stays page: pick dates and guests, see the full price "
            "(nights, cleaning, deposit) and pay through SSLCommerz. Instant-book stays confirm at once; others are approved "
            "by the host within 24 hours. Each guest gets a gate pass for arrival. Refunds follow the stay's cancellation "
            "policy (flexible, moderate or strict), and the deposit comes back after check-out.",
         bn="স্টে পাতায় রাত হিসেবে সাজানো ফ্ল্যাট বুক করুন: তারিখ ও অতিথি বাছুন, পুরো দাম দেখুন (রাত, পরিষ্কার, জামানত) এবং SSLCommerz "
            "দিয়ে দিন। ইনস্ট্যান্ট বুক সাথে সাথে নিশ্চিত হয়; বাকিগুলো হোস্ট ২৪ ঘণ্টায় অনুমোদন করেন। প্রত্যেক অতিথি আসার জন্য গেট পাস পান। "
            "ফেরত স্টের বাতিল নীতি (ফ্লেক্সিবল, মডারেট বা স্ট্রিক্ট) অনুযায়ী, আর চেক-আউটের পর জামানত ফেরত আসে।",
         links=[("Stays", "স্টে", "/stays/"), ("My bookings", "আমার বুকিং", "/stays/my/")]),
    dict(key="host", roles=["owner"],
         kw=["host", "hosting", "list stay", "short stay dibo", "airbnb dibo", "flat bhara", "ভাড়া", "হোস্ট", "payout",
             "earning", "ay", "আয়", "calendar", "ক্যালেন্ডার", "price per night"],
         en="To host, open Hosting and add a stay from one of your published flats in a sector where short stays are allowed. "
            "Set the nightly and weekend price, rules and calendar; an officer approves it. Add a payout account (bank, bKash "
            "or Nagad); your share is paid after each guest checks out, minus the platform commission.",
         bn="হোস্ট করতে হোস্টিং খুলে যে সেক্টরে শর্ট স্টে অনুমোদিত সেখানে আপনার প্রকাশিত ফ্ল্যাট থেকে স্টে যোগ করুন। রাত ও সপ্তাহান্তের "
            "দাম, নিয়ম ও ক্যালেন্ডার দিন; অফিসার অনুমোদন করেন। পেআউট অ্যাকাউন্ট (ব্যাংক, বিকাশ বা নগদ) দিন; প্রত্যেক অতিথি চেক-আউট "
            "করার পর কমিশন বাদে আপনার অংশ পাঠানো হয়।",
         links=[("Hosting", "হোস্টিং", "/stays/host/"), ("Payout account", "পেআউট অ্যাকাউন্ট", "/stays/host/payout-account/")]),
    dict(key="tender_owner", roles=["owner"],
         kw=["developer", "joint venture", "jv", "construction", "build my", "nirman", "নির্মাণ", "জয়েন্ট", "tender",
             "টেন্ডার", "interior", "ইন্টেরিয়র", "bid compare", "award"],
         en="Owners invite developers from My tenders: choose construction, joint venture or interior work, describe the "
            "plot or flat, the floors or rooms and a closing date. Bids stay sealed until the tender closes; then compare "
            "them side by side, shortlist and award one. The agreement and project progress are tracked under Projects.",
         bn="মালিকেরা আমার টেন্ডার থেকে ডেভেলপার আহ্বান করেন: নির্মাণ, জয়েন্ট ভেঞ্চার বা ইন্টেরিয়র বাছুন, প্লট বা ফ্ল্যাট, তলা বা ঘর ও "
            "শেষ তারিখ দিন। টেন্ডার বন্ধ না হওয়া পর্যন্ত বিড গোপন থাকে; তারপর পাশাপাশি তুলনা করে শর্টলিস্ট ও একটি বেছে নিন। চুক্তি ও "
            "কাজের অগ্রগতি প্রজেক্টে দেখা যায়।",
         links=[("My tenders", "আমার টেন্ডার", "/tenders/mine/"), ("Projects", "প্রজেক্ট", "/tenders/projects/")]),
    dict(key="tender_dev", roles=["developer"],
         kw=["bid", "bidding", "tender", "টেন্ডার", "বিড", "dor", "দর", "sealed", "portfolio", "company profile", "site visit",
             "withdraw"],
         en="Developers see open tenders on Open tenders. Read the scope, ask for a site visit if needed, and place one bid "
            "with your price or owner share, handover time and specification. Prices are sealed until the tender closes; "
            "you can change or withdraw your bid until then. Keep your company portfolio up to date: owners look at it.",
         bn="ডেভেলপাররা খোলা টেন্ডারে টেন্ডার দেখেন। কাজের বিবরণ পড়ুন, দরকার হলে সাইট ভিজিট চান, এবং দাম বা মালিকের অংশ, হস্তান্তরের "
            "সময় ও স্পেসিফিকেশন দিয়ে একটি বিড দিন। টেন্ডার বন্ধ না হওয়া পর্যন্ত দর গোপন থাকে; ততক্ষণ বিড বদলাতে বা তুলে নিতে পারবেন। "
            "কোম্পানির পোর্টফোলিও হালনাগাদ রাখুন: মালিকেরা এটি দেখেন।",
         links=[("Open tenders", "খোলা টেন্ডার", "/tenders/open/"), ("My bids", "আমার বিড", "/tenders/bids/"),
                ("Portfolio", "পোর্টফোলিও", "/tenders/portfolio/")]),
    dict(key="service_req", roles=["owner", "visitor"],
         kw=["service", "repair", "mistri", "মিস্ত্রি", "electrician", "plumber", "ac", "cleaning", "clean", "paint", "সার্ভিস",
             "মেরামত", "ঠিক করা", "নষ্ট", "nosto", "kharap", "quote", "কোটেশন"],
         en="Ask for a repair from Request a service: choose the category, describe the problem with a photo and pick a "
            "time. Verified shops in your sector send quotes; accept one and follow the job status. Pay through the platform "
            "only after the work is done and you confirm it.",
         bn="সার্ভিস অনুরোধ থেকে মেরামত চান: ক্যাটাগরি বাছুন, ছবি দিয়ে সমস্যা লিখুন এবং সময় বাছুন। আপনার সেক্টরের যাচাই করা দোকান "
            "কোটেশন পাঠায়; একটি গ্রহণ করে কাজের অবস্থা দেখুন। কাজ শেষ হয়ে আপনি নিশ্চিত করার পরেই প্ল্যাটফর্মে টাকা দিন।",
         links=[("Request a service", "সার্ভিস অনুরোধ", "/services/requests/new/"), ("Home services", "হোম সার্ভিস", "/services/")]),
    dict(key="service_shop", roles=["service"],
         kw=["more request", "beshi kaj", "job", "kaj pabo", "কাজ পাব", "request", "অনুরোধ", "quote", "rating", "review",
             "offer", "service list", "sector add"],
         en="Shops get requests that match their categories and sectors. Keep your offerings and sectors complete, quote "
            "quickly, update the job status as you work, and ask happy customers to rate you: rating and response time "
            "decide who sees requests first.",
         bn="দোকান নিজের ক্যাটাগরি ও সেক্টরের সাথে মেলে এমন অনুরোধ পায়। সার্ভিস ও সেক্টর পূর্ণ রাখুন, দ্রুত কোটেশন দিন, কাজের অবস্থা "
            "হালনাগাদ করুন, এবং সন্তুষ্ট গ্রাহককে রেটিং দিতে বলুন: রেটিং ও সাড়া দেওয়ার সময় ঠিক করে কে আগে অনুরোধ দেখবে।",
         links=[("Service requests", "সার্ভিস অনুরোধ", "/services/requests/")]),
    dict(key="gate", roles=None,
         kw=["gate", "gate pass", "guest pass", "visitor pass", "গেট", "পাস", "security", "nirapotta", "নিরাপত্তা", "qr"],
         en="Owners make gate passes for their guests from Gate passes; the guest shows the QR code at the gate and security "
            "checks it. Short-stay guests get a pass automatically with their booking.",
         bn="মালিকেরা গেট পাস থেকে অতিথির জন্য পাস বানান; অতিথি গেটে QR কোড দেখান এবং নিরাপত্তা কর্মী যাচাই করেন। শর্ট স্টের অতিথি "
            "বুকিংয়ের সাথে নিজে থেকেই পাস পান।",
         links=[("Gate passes", "গেট পাস", "/gate/passes/")]),
    dict(key="support", roles=None,
         kw=["help", "support", "problem", "complain", "complaint", "dispute", "obhijog", "অভিযোগ", "সমস্যা", "সাহায্য",
             "ticket", "help desk", "contact", "jogajog", "human", "officer", "manush"],
         en="For anything I cannot solve, open a support ticket from Support: choose the topic, describe it and attach a "
            "screenshot. The help desk answers every working day. For a problem with a booking or job, raise a dispute from "
            "that booking or job so the payment is held until it is settled.",
         bn="আমি সমাধান করতে না পারলে সাপোর্ট থেকে টিকিট খুলুন: বিষয় বাছুন, লিখুন ও স্ক্রিনশট দিন। হেল্প ডেস্ক প্রতি কর্মদিবসে উত্তর দেয়। "
            "বুকিং বা কাজে সমস্যা হলে সেই বুকিং বা কাজ থেকে ডিসপিউট তুলুন, মীমাংসা না হওয়া পর্যন্ত টাকা আটকে থাকবে।",
         links=[("Support", "সাপোর্ট", "/support/"), ("Questions and answers", "প্রশ্ন ও উত্তর", "/help/")]),
    dict(key="password", roles=None,
         kw=["password", "forgot", "login problem", "cannot login", "log in", "otp", "code", "পাসওয়ার্ড", "লগইন", "কোড আস",
             "vule gechi", "bhule gechi", "ভুলে গেছি", "security"],
         en="Forgot your password? Use Forgot password on the login page; a code comes to your email or mobile. You can log "
            "in with email or mobile. Never share a code or password with anyone, including staff or me.",
         bn="পাসওয়ার্ড ভুলে গেলে লগইন পাতায় পাসওয়ার্ড রিসেট ব্যবহার করুন; ইমেইল বা মোবাইলে কোড আসবে। ইমেইল বা মোবাইল দিয়ে লগইন করা "
            "যায়। কোড বা পাসওয়ার্ড কাউকে দেবেন না, স্টাফ বা আমাকেও না।",
         links=[("Log in", "লগইন", "/accounts/login/"), ("Reset password", "পাসওয়ার্ড রিসেট", "/accounts/password-reset/")]),
    dict(key="language", roles=None,
         kw=["bangla", "bengali", "english", "language", "ভাষা", "বাংলা", "ইংরেজি"],
         en="Switch the whole site between Bangla and English with the globe button at the top. I answer in the language "
            "you write in: Bangla, English or Banglish.",
         bn="উপরের গ্লোব বোতাম দিয়ে পুরো সাইট বাংলা ও ইংরেজিতে বদলান। আপনি যে ভাষায় লেখেন আমি সেই ভাষায় উত্তর দিই: বাংলা, ইংরেজি বা বাংলিশ।",
         links=[]),
    # staff desks
    dict(key="staff_verify", roles=["staff"],
         kw=["queue", "verification queue", "approve account", "review listing", "officer", "desk", "অনুমোদন"],
         en="Officers work from the Staff desk: Account verification (check papers, approve, ask for more or reject), "
            "Listing review, Tender review, Stay approval, Reported chats and the Guest register. Every decision is logged.",
         bn="অফিসাররা স্টাফ ডেস্ক থেকে কাজ করেন: অ্যাকাউন্ট যাচাই (কাগজ দেখে অনুমোদন, আরও চাওয়া বা বাতিল), লিস্টিং পর্যালোচনা, টেন্ডার "
            "পর্যালোচনা, স্টে অনুমোদন, রিপোর্ট করা চ্যাট ও অতিথি রেজিস্টার। প্রতিটি সিদ্ধান্ত লগে থাকে।",
         links=[("Account verification", "অ্যাকাউন্ট যাচাই", "/verification/staff/"), ("Listing review", "লিস্টিং পর্যালোচনা", "/property/staff/")]),
    dict(key="staff_finance", roles=["staff"],
         kw=["finance", "accounts", "ledger", "journal", "income", "vat", "bank", "reconcile", "gross", "net", "hisab", "হিসাব",
             "আয়", "sslcommerz charge", "trial balance", "balance sheet"],
         en="The Finance desk shows income, SSLCommerz charges, bank deductions, VAT, money held for stays and jobs, the "
            "journal and ledger, trial balance, income statement and balance sheet, bank reconciliation and period close.",
         bn="ফিন্যান্স ডেস্কে আয়, SSLCommerz চার্জ, ব্যাংক কর্তন, ভ্যাট, স্টে ও কাজের জন্য আটকে রাখা টাকা, জার্নাল ও লেজার, ট্রায়াল ব্যালেন্স, "
            "আয় বিবরণী ও ব্যালেন্স শিট, ব্যাংক মিলানো ও পিরিয়ড বন্ধ দেখা যায়।",
         links=[("Finance", "ফিন্যান্স", "/finance/")]),
]

GREETINGS = ["hi", "hello", "hey", "salam", "assalamu", "assalamualaikum", "আসসালামু", "হ্যালো", "হাই", "kemon acho", "kemon achen",
             "কেমন আছ", "good morning", "good evening", "nomoskar", "নমস্কার", "shuvo", "শুভ"]
THANKS = ["thanks", "thank you", "dhonnobad", "ধন্যবাদ", "thx", "ok thanks", "অনেক ধন্যবাদ"]

# Banglish markers: Bangla written in English letters.
BANGLISH = {"ami", "amar", "apni", "apnar", "tumi", "tomar", "ki", "kivabe", "kibhabe", "kemne", "koto", "kothay", "kobe",
            "ache", "achen", "nai", "nei", "hobe", "korbo", "korte", "kore", "chai", "chaile", "dao", "den", "bolo", "bolen",
            "jante", "parbo", "pari", "keno", "ekhon", "taka", "tk", "dam", "daam", "bari", "basa", "bhara", "valo", "bhalo",
            "ta", "ti", "gula", "gulo", "jodi", "tahole", "ar", "o", "na", "naki", "lagbe", "jabe", "jay", "hoy", "korechi",
            "dekhte", "dekhao", "khujchi", "kinbo", "thakbo", "acho", "bujhi", "bujhlam", "kemon"}

SUGGESTIONS = {
    "guest": {"en": ["How do I register?", "What are the fees?", "Show flats in Sector 7", "How does booking a stay work?"],
              "bn": ["কীভাবে নিবন্ধন করব?", "ফি কত?", "সেক্টর ৭-এ ফ্ল্যাট দেখাও", "স্টে বুকিং কীভাবে হয়?"]},
    "owner": {"en": ["How do I post my plot?", "When does my registration end?", "How do I host a short stay?", "Find developers for my plot"],
              "bn": ["প্লট কীভাবে পোস্ট করব?", "আমার নিবন্ধনের মেয়াদ কবে শেষ?", "শর্ট স্টে কীভাবে দেব?", "প্লটের জন্য ডেভেলপার কীভাবে পাব?"]},
    "visitor": {"en": ["Show 3-bedroom flats under 2 crore", "Book a stay this weekend", "How do I message an owner?", "Request a repair"],
                "bn": ["২ কোটির মধ্যে ৩ বেডের ফ্ল্যাট", "এই সপ্তাহান্তে স্টে বুক", "মালিককে কীভাবে মেসেজ করব?", "মেরামতের অনুরোধ"]},
    "developer": {"en": ["Which tenders are open?", "How do sealed bids work?", "Can I change my bid?", "Ask for a site visit"],
                  "bn": ["কোন টেন্ডার খোলা আছে?", "গোপন বিড কীভাবে কাজ করে?", "বিড কি বদলানো যায়?", "সাইট ভিজিট কীভাবে চাইব?"]},
    "service": {"en": ["How do I get more requests?", "How do I send a quote?", "When do I get paid?", "Update my sectors"],
                "bn": ["কীভাবে বেশি অনুরোধ পাব?", "কোটেশন কীভাবে পাঠাব?", "টাকা কবে পাব?", "সেক্টর কীভাবে হালনাগাদ করব?"]},
    "staff": {"en": ["What is waiting for review?", "How do I approve an account?", "Where is the income statement?", "How do I post a notice?"],
              "bn": ["কী কী পর্যালোচনার অপেক্ষায়?", "অ্যাকাউন্ট কীভাবে অনুমোদন করব?", "আয় বিবরণী কোথায়?", "নোটিশ কীভাবে দেব?"]},
}
