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
