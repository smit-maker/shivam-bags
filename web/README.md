# Web preview

`index.html` is the bag configurator: a live 3D bag (three.js) that rebuilds
when size, GSM, colour, print, logo and sides change, with prices for
1,000 / 2,000 / 5,000 / 5,000+ bags.

## Run on localhost

```bash
git clone https://github.com/smit-maker/shivam-bags.git
cd shivam-bags/web
python -m http.server 8000
```

Then open http://localhost:8000 in the browser.

## Prices

Edit the `PRICING` block near the top of the script in `index.html`:
- `TIERS` — confirmed plain-bag rates for 16 × 18 × 5 in, 100 GSM.
- `ADD` — laminated and printing charges (sample values for now).
Other sizes and GSM scale by fabric weight against the 16 × 18 × 5 / 100 GSM bag.
