# Shivam Bags — Requirements (v0.1)

Business: custom bags, made to order.

## Goal
A bag configurator. The customer picks options, sees a 3D bag, and gets a price.
The 3D bag models and images are made in Blender.

## Options the customer picks

| # | Option | Details |
|---|--------|---------|
| 1 | Size | Height, width, and side strap (patti / gusset) size |
| 2 | Material | Material type |
| 3 | GSM grade | Several GSM grades; each grade has its own price |
| 4 | Printing | Printed or without print |
| 5 | Print / colour sides | Single side or double side |
| 6 | Quantity | Price slabs: 100, 500, 1000 |

## Price
Price = size + material/GSM + printing + sides, applied to the quantity slab (100 / 500 / 1000).

## Still to confirm
- [ ] Reference images (owner is sending)
- [ ] Bag types (e.g. D-cut, W-cut, loop handle, box bag)
- [ ] Materials list and GSM grades
- [ ] Price table for each GSM grade, print option, sides and quantity slab
- [ ] Size limits (min/max height, width, side strap) and units (inch / cm)
- [ ] Output: website configurator, rendered images only, or both
