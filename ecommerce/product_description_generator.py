# One product
python product_description_generator.py describe \
  --name "AquaPure Steel Bottle" \
  --features "750ml; keeps cold 24h; BPA-free" \
  --category "Drinkware" --audience "gym-goers" \
  --marketplace amazon --price "₹899"

# Many products from a CSV
python product_description_generator.py batch \
  --input sample_products.csv --output listings.csv --marketplace etsy
