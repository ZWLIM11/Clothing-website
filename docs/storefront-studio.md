# Storefront studio

The pilot uses the existing CY Uniform and Memoire Gift catalogues. Unit prices are stored in sen. Quantity presets calculate the merchandise amount at the configured threshold. An empty tier table uses the base price at every quantity. Only Sales can confirm the final quotation. Keep published samples labelled until the seller approves replacements.

## Customer trial

1. Open /shop/cy/ or /shop/mg/ and choose a product thumbnail. Enter a short name or choose a PNG or JPEG for a private preview. The default LUMERA mark is illustrative and is never added to an order automatically.
2. Compare the original image and the branded sample using the slider. Choose 360° to inspect a model, drag or use the range control to rotate, then open the gift kit lid. WebGL is optional. The eight built-in illustrations have matching models. The generic overlay for other photographs is indicative only.
3. Continue to the product, choose colour, finish and quantity, then allocate garment sizes. The lettering is included in the specification when provided. Preview files remain local. Attach an authorised original at checkout if needed.
4. For a custom mix, open /build-a-gift/. Choose one to six distinct products and a budget per recipient. The quote list stores separate lines and a shared packing note. Recheck that note when changing a line. Packaging, customisation, tax and delivery require confirmation.
5. Use sample contact information for guest enquiries on the pilot. A submitted request reaches Sales and returns a reference. No automated mail is sent to a guest. WhatsApp opens a draft on an external service. Never send test requests to the seller.

## Operations

Guest contact information appears in the Sales view of the relevant project. Guests have no login or approval authority. Sales must check the contact independently before linking to an active buyer with the same registered email. For a phone-only enquiry, use direct follow-up. Formal buyer approvals require a registered buyer account.

Under Staff desk → Catalogue → Project gallery & review approvals, catalogue staff can publish an approved photo and description against a delivered, closed project, or remove the project. Obtain and retain customer permission separately. Verify that photos and text are suitable for public display. Never publish pilot data. A signed-in buyer can submit or withdraw an anonymous review on a completed order. Changed reviews need approval again. The public gallery displays labelled examples while no projects have been published. No synthetic ratings or endorsements are seeded.

## Public discovery

The storefront has English, Bahasa Malaysia and Simplified Chinese shopping text. Custom catalogue text, buyer notes and staff records remain in their original language. Update shop/storefront.txt using one English, Malay and Chinese entry per line separated by vertical bars. Keep stored option values stable.

- STOREFRONT_URL is the public origin used for canonical links, social images, robots.txt and sitemap.xml. Change it when moving to the final domain.
- SEARCH_CONSOLE_TOKEN takes just the content value from the verification meta tag. Leave it unset until the property owner supplies a token. After configuring it, verify the public origin in Search Console and submit /sitemap.xml.
- GA_MEASUREMENT_ID is empty by default. Leave unset for this pilot. Before enabling it, review privacy disclosures and GA settings, including enhanced measurement and form tracking. With a valid ID, public catalogue pages ask for opt-in before loading Google scripts. Declining or disabling measurement prevents new events. Staff and checkout pages do not load analytics. The explicit page view omits the query and referrer. No logo or contact details are included in custom events.

## Assets

shop/static/three-store.js is an on-demand ESM subset of Three.js 0.187.0, bundled with esbuild 0.28.2. See three-LICENSE.txt. To regenerate, use a module re-exporting the Three.js classes referenced by models3d.js and RoundedBoxGeometry from three/addons/geometries/RoundedBoxGeometry.js, then bundle as minified ESM. The two six-second silent clips are illustrative renders of the same shirt and box models, with 144 frames each. No remote assets, analytics IDs or third-party playback account are needed.

## Trying the design and team tools

1. Open /lookbook/cy/ or /lookbook/mg/. Filter the current catalogue by collection, branding, quantity or maximum product price per person. Print the results or use the browser’s Save as PDF option. Prices follow the product quantity tiers and exclude extra services.
2. Open a product. Use Position logo to move, rotate and resize your mark. Save mockup exports a local PNG. 3D models, positions and magnified weaves are illustrations. Attach the original artwork at enquiry time. Select a sample request if the team needs a physical check. Sales must confirm special cuts, samples and delivery.
3. On a sized CY item, select Collect team sizes and create a link. Only share the participant link. To test, open it in a separate browser profile and save a size. Return to the organiser page, select Finish collection and Use these sizes. The same tab restores the text and controls. Files stay local and need to be selected again. Resolve any shortfall against the product minimum before saving.
4. Open /build-a-gift/ to preview gift sleeves and include one in a saved brief. Use /projects/ for order progress, artwork comparison, feedback pins and Studio rewards.

### Assumptions and limits

- The product page shows a planning scenario per line. See shop/atelier.py for the rates. Example per-unit charges are RM5 embroidery, RM3 screen printing, RM2.50 logo printing, RM1.50 wrapping or RM4 sleeves. Local and interstate couriers add RM18 and RM35 respectively. Sales enters the actual quotation. No charge or reservation is created by a preview.
- Arrival estimates use the current released backlog, 100 uniforms or 200 gift units per weekday, two days of preparation for plain goods or five for branding, plus three for courier deliveries. They assume approval now and available stock. They exclude public holidays, special cuts and sample review. Planning sets a promised date separately.
- Collections accept up to 5,000 responses each and expire after 14 days. Participants provide a size only. A random browser cookie supplies a per-collection digest so respondents can revise or remove a choice while open. Different browsers can submit separately. Signed-in organisers use their account. Guests need the original browser cookie. Organisers can delete the link and responses early. Starting another collection clears expired records.
- Quote reminders are opt-in on the same browser while the cart exists. No marketing messages are sent. Referral links are generated on request. A completed eligible order earns 10 pilot points and a completed referral earns 5. Demo training orders and cancellations are excluded. No money, redeemable credit or automatic discounts are involved.
- Analytics and site verification remain unconfigured on the pilot.

### Department checks

Sales can move a lead to Contacted, Waiting on client or Priority by dragging or using Move. The lane is independent of quote acceptance. Planning shows 14 promised dates and missing promises. Finance and Management use accepted orders, excluding tax from estimated gross profit and skipping quotes with no cost. The four-week balance view uses promised delivery dates. Purchasing compares the latest recorded unit costs per supplier and variant.

The warehouse highlights five or fewer available units. Search by SKU there. Production, QC and Dispatch can search the current tickets by reference or scan printed QR labels. A camera button appears where native barcode detection and camera access are available. Typing or a USB scanner works without camera access. Scanning only filters results.

Production photos require explicit sharing for the current buyer. QC photos remain internal. Withdrawing a shared photo removes portal access, though a previously saved copy cannot be recalled. Visible buyer pages poll progress every 20 seconds and prompt for a fresh page before acting on changed orders. The inspection form requires item, finish and packing checks. Dispatch requires the packed count to match the shipment quantity.
