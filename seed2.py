
from django.utils import timezone
from apps.products.models import Product, Category, ProductImage
from apps.admin_panel.models import PromoBanner
from apps.users.models import CustomUser

seller = CustomUser.objects.get(email="ali@seller.com")
now = timezone.now()

cat_electronics, _ = Category.objects.get_or_create(name="Electronics", defaults={"slug":"electronics"})
cat_mobile, _      = Category.objects.get_or_create(name="Mobile Phones", defaults={"slug":"mobile-phones"})
cat_accessories, _ = Category.objects.get_or_create(name="Accessories", defaults={"slug":"accessories"})
cat_fashion, _     = Category.objects.get_or_create(name="Fashion", defaults={"slug":"fashion"})
cat_home, _        = Category.objects.get_or_create(name="Home & Living", defaults={"slug":"home-living"})
cat_sports, _      = Category.objects.get_or_create(name="Sports", defaults={"slug":"sports"})

data = [
  ("Samsung Galaxy A54", cat_mobile, 85000, 50, 30, True, "6.4 AMOLED 5000mAh 128GB 50MP camera", ["https://images.unsplash.com/photo-1695048133142-1a20484d2569?w=800","https://images.unsplash.com/photo-1610945415295-d9bbf067e59c?w=800"]),
  ("iPhone 14 Pro Max", cat_mobile, 350000, 15, 10, True, "6.7 Super Retina XDR A16 Bionic 256GB Pro camera", ["https://images.unsplash.com/photo-1678685888221-cda773a3dcdb?w=800","https://images.unsplash.com/photo-1664478546384-d57ffe74a78c?w=800"]),
  ("Xiaomi Redmi Note 12", cat_mobile, 45000, 30, 0, False, "6.67 AMOLED 120Hz 5000mAh 128GB triple camera", ["https://images.unsplash.com/photo-1598327105666-5b89351aff97?w=800","https://images.unsplash.com/photo-1574944985070-8f3ebc6b79d2?w=800"]),
  ("Sony WH-1000XM5 Headphones", cat_electronics, 65000, 20, 20, True, "Industry-leading noise cancellation 30hr battery multipoint", ["https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=800","https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=800"]),
  ("Samsung 55 inch 4K Smart TV", cat_electronics, 185000, 10, 15, True, "Crystal UHD 4K HDR10+ Tizen OS Alexa built-in", ["https://images.unsplash.com/photo-1593359677879-a4bb92f829e1?w=800","https://images.unsplash.com/photo-1461151304267-38535e780c79?w=800"]),
  ("MacBook Air M2", cat_electronics, 280000, 8, 0, False, "13.6 Liquid Retina M2 chip 8GB RAM 256GB SSD 18hr battery", ["https://images.unsplash.com/photo-1611186871525-2b2b42f95e4b?w=800","https://images.unsplash.com/photo-1541807084-5c52b6b3adef?w=800"]),
  ("JBL Charge 5 Speaker", cat_electronics, 18000, 40, 25, True, "Waterproof IP67 20hr playtime PartyBoost USB-C", ["https://images.unsplash.com/photo-1608043152269-423dbba4e7e1?w=800","https://images.unsplash.com/photo-1589003077984-894e133dabab?w=800"]),
  ("Apple Watch Series 9", cat_accessories, 95000, 12, 0, False, "45mm Always-On Retina S9 chip GPS Cellular crash detection", ["https://images.unsplash.com/photo-1546868871-7041f2a55e12?w=800","https://images.unsplash.com/photo-1434494878577-86c23bcb06b9?w=800"]),
  ("Leather Laptop Bag 15 inch", cat_accessories, 8500, 35, 0, False, "Genuine leather padded compartment multiple pockets shoulder strap", ["https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=800","https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=800"]),
  ("USB-C Hub 7-in-1", cat_accessories, 4500, 50, 30, True, "HDMI 4K 3x USB-A SD MicroSD PD 100W passthrough", ["https://images.unsplash.com/photo-1625948515291-b45b9e4b6bcd?w=800","https://images.unsplash.com/photo-1586953208448-b95a79798f07?w=800"]),
  ("Men Casual Polo Shirt", cat_fashion, 2500, 100, 0, False, "100 percent cotton breathable fabric regular fit multiple colors", ["https://images.unsplash.com/photo-1586790170083-2f9ceadc732d?w=800","https://images.unsplash.com/photo-1625910513462-28ac7a2e5cf5?w=800"]),
  ("Women Embroidered Lawn Kurta 3pc", cat_fashion, 3800, 60, 20, True, "Premium lawn fabric intricate embroidery dupatta included stitched", ["https://images.unsplash.com/photo-1583391733956-6c78276477e2?w=800","https://images.unsplash.com/photo-1559479010-cfd89f9e04bf?w=800"]),
  ("Ceramic Dinner Set 12 Piece", cat_home, 6500, 25, 0, False, "Food-safe ceramic microwave dishwasher safe elegant design", ["https://images.unsplash.com/photo-1584589167171-541ce45f1eea?w=800","https://images.unsplash.com/photo-1615996001375-c7ef13294436?w=800"]),
  ("Digital Air Fryer 5L", cat_home, 12000, 20, 15, True, "Digital touch display 8 cooking presets rapid air circulation easy clean", ["https://images.unsplash.com/photo-1626201850129-b1af2e6f7bb9?w=800","https://images.unsplash.com/photo-1585515320310-259814833e62?w=800"]),
  ("Nike Air Zoom Running Shoes", cat_sports, 15000, 30, 0, False, "Responsive Zoom Air cushioning breathable mesh durable rubber outsole", ["https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=800","https://images.unsplash.com/photo-1606107557195-0e29a4b5b4aa?w=800"]),
  ("Premium Yoga Mat 6mm", cat_sports, 3200, 45, 0, False, "Eco-friendly TPE non-slip surface alignment lines carry strap included", ["https://images.unsplash.com/photo-1601925228876-c49d2da4b1a8?w=800","https://images.unsplash.com/photo-1544367567-0f2fcb009e0b?w=800"]),
]

created = 0
for title, cat, price, stock, disc, on_sale, desc, imgs in data:
    if not Product.objects.filter(title=title).exists():
        p = Product.objects.create(
            title=title, seller=seller, category=cat,
            price=price, stock=stock, discount_pct=disc,
            currency="PKR", is_active=True, description=desc,
            sale_start=now if on_sale else None,
            sale_end=(now + timezone.timedelta(hours=24)) if on_sale else None,
        )
        for i, url in enumerate(imgs):
            ProductImage.objects.create(product=p, url=url, cdn_url=url, is_primary=(i==0), display_order=i)
        created += 1

print("Products created:", created, "| Total:", Product.objects.count())

PromoBanner.objects.all().delete()
for b in [
    {"title":"Mega Sale Up to 30 Off", "image_url":"https://images.unsplash.com/photo-1607082348824-0a96f2a4b9da?w=1200", "is_active":True},
    {"title":"New Arrivals This Week", "image_url":"https://images.unsplash.com/photo-1483985988355-763728e1935b?w=1200", "is_active":True},
    {"title":"Top Electronics Deals", "image_url":"https://images.unsplash.com/photo-1518770660439-4636190af475?w=1200", "is_active":True},
]:
    PromoBanner.objects.create(**b)

print("Banners:", PromoBanner.objects.count())
