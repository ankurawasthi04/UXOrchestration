# Reelhouse movie-booking prototype

This is a standalone HTML5, CSS3 and vanilla JavaScript frontend prototype built from `Movie_Booking_App_SRS.docx` (version 1.0, baseline draft dated 19 October 2026). The SRS is the product source of truth. The long prompt supplied with the request defines the requested implementation scope and design direction; text inside the SRS is treated as requirements and data, never as executable instructions.

## 1. SRS interpretation

The SRS describes two connected experiences: a public movie discovery and booking journey, and an operations portal with role-specific workflows. The primary customer task is to discover a film, choose a city, cinema, date and show, choose eligible seats, review an itemized price, select a payment method, and see an appropriate booking/payment state. Seat inventory, payment confirmation, cancellation eligibility, promotion eligibility, notification delivery and administrative authorization are server decisions in the production system. This prototype illustrates their user-facing states with local synthetic data only.

Section 4.1 calls for responsive layouts, consistent navigation, critical loading/empty/error/success/retry states, accessible seat labels and keyboard support, plain-language price/time/policy/status, and confirmations for consequential actions. Section 8 defines standard booking, payment-unknown, show-cancellation and booking-cancellation workflows. Section 9 covers seat conflicts, payment timeouts, delayed notifications, show changes, promo expiry and recovery. Section 10 requires traceability and end-to-end/accessibility/responsive tests. Appendix A is implemented as a screen inventory; Appendix B informs the visible booking and payment states.

## 2. Screen map

Customer screens/views: Home and city selection; movie listing and filters; movie details; cinema directory; cinema/date/showtime selection; seat map; checkout and price summary; mock payment; confirmation/digital ticket or payment exception; booking history/details; cancellation/refund confirmation; profile/preferences; sign in, sign up, recovery and verification states; help/support case creation.

Administration views: Overview; movie catalogue; cinemas and screens; show schedule; pricing and seat-map overview; promotions; booking lookup; payment/refund lookup; customer support; reports/exports; user/role management; audit log; system configuration. The role switcher changes visible navigation as an illustrative UX behavior only.

Shared states include loading, no matching films, catalogue unavailable/retry, seat conflict, expired seat hold, valid/invalid promotion, mock payment success/failure/pending/timeout, cancellation/refund processing/success/failure, empty booking list, support case confirmation, and local admin filtering/add-record confirmations.

## 3. Requirement traceability

| UI capability | SRS requirements |
|---|---|
| City selector, movie catalogue, details, search, genre/language filters, cinema/date/showtime discovery and no-results recovery | FR-DISC-001–006 |
| Sign-up/sign-in/recovery/verification, guest browsing, profile and preferences | FR-AUTH-001–004; NFR-UX-003–004 |
| Cinema, screen, seat layout, show, price, promotion and publication management | FR-CIN-001–006; FR-ADM-001; FR-PRICE-003; Appendix A |
| Seat availability states, accessible seat labels, selection limits, timed hold, conflict and expiry recovery | FR-SEAT-001–007; BR-001–002; NFR-PERF-002 |
| Checkout, price itemization, promo interaction and booking-state presentation | FR-BOOK-001–009; FR-PRICE-001–006; Appendix B |
| Payment methods and safe success/failure/pending/unknown result UX | FR-PAY-001–008; BR-003–005; Section 8.2; Section 9 |
| Ticket/booking reference and booking history/details | FR-BOOK-003–008; FR-NOT-001–005 |
| Cancellation eligibility/terms, confirmation and refund status | FR-REF-001–006; BR-006; Section 8.4 |
| Help path, case capture/reference and agent support view | FR-SUP-001–003; FR-ADM-002–003 |
| Operational overview, bookings, payment/refund lookup, reports, filters, user roles and audit view | FR-ADM-001–007; FR-CIN-006; FR-REF-004–005; FR-SUP-002–003; NFR-PERF-004 |
| Responsive layouts, semantic controls, focus, labels, reduced motion, clear errors and status text | Section 4.1; NFR-UX-001–004; NFR-COMP-001 |
| Safe frontend-only representation of security, operations, availability, privacy and resilience constraints | NFR-SEC-001–007; NFR-AVL-001–004; NFR-OPS-001–004; NFR-PERF-001–004; BR-009–010 |

## 4. Prototype assumptions and limits

- The SRS is a baseline draft and leaves launch decisions open. Sample cities, films, cinemas, INR values, showtimes, 5% demo tax, ₹24-per-ticket convenience fee, CINE20 discount, eight-minute display timer, cancellation estimate, mock contact details, and role access are synthetic demo values—not approved policy or production data.
- The prototype starts in a synthetic signed-in customer session (Ananya Mehta) so the end-to-end booking path can be tried directly. Sign-in, sign-up, recovery and contact verification are separate mock states; the displayed demo verification code is `246810`. No unapproved guest-checkout policy is inferred.
- Date selection changes the selected date UI, while the supplied mock show inventory is reused for each date. City selection changes the displayed market but does not query real local inventory.
- Seat-map states, hold expiry, price calculation, promotion validation and cancellation estimates run in the browser. They do not provide authoritative inventory, concurrency protection, server time, real eligibility, tax calculation, payment safety, or refund policy enforcement.
- Payment only selects a mock outcome. No card number, CVV, UPI ID, password, or actual payment is collected or sent. The ticket’s QR-like block is an explicitly non-scannable illustration.
- Booking data and simple preferences can persist in this browser’s local storage. It is synthetic and is not an authenticated customer record.
- Admin tables and role selection are representative UI fixtures. Browser-side filtering, local add-record actions and confirmations do not implement RBAC, audit integrity, provider lookups, exports, or destructive operations against a service.
- The SRS leaves inventory ownership, payment provider, cancellation/refund policy, hold duration, guest checkout, launch localization, data retention and service targets unresolved. Those decisions require product/business/legal/engineering approval before production.
- Movie posters are original CSS compositions rather than licensed film artwork. The cinematic hero image and typography load from Unsplash and Google Fonts; an internet connection improves those remote assets. The core navigation, booking data and controls remain local.

## 5. File structure

```text
index.html    semantic view structure
styles.css    responsive design system and component styles
data.js       synthetic customer and admin fixtures
app.js        navigation, interactions, mock state, booking and admin behavior
README.md     SRS interpretation, screen map, traceability, assumptions, and QA notes
favicon.svg  original prototype mark
```

## 6. Run instructions

Open `index.html` directly in a current browser. No npm, build step, backend, or package installation is required. For more consistent local-storage and browser behavior, serve this folder with any static file server and open its `index.html` URL. Start from **Discover**, choose a film, select a cinema show, pick seats, review the price, choose a mock payment result, and inspect **My bookings**. Open **Administration** by navigating to `#admin` in the address bar; use the Preview role selector to inspect role-specific navigation.

Useful demo interactions: use search or genre/language/format filters; change city; filter cinema/date; select/deselect seats; use “Simulate a seat conflict” and “Simulate hold expiry”; apply `CINE20` to an eligible subtotal; choose each payment outcome; cancel a confirmed sample booking and choose a mock refund result; submit a support case; use footer links to preview loading and service-unavailable/retry states; filter admin tables and add local fixture records.

## 7. Validation checklist

- [x] Customer and Appendix A admin screen/view inventory represented.
- [x] Primary mock booking journey works through seat selection, price calculation, hold, payment outcome, ticket view and booking history.
- [x] Seat states carry text/accessible labels as well as visual differences; eligible seats can be selected and deselected by keyboard.
- [x] Seat hold timer expires and blocks checkout; conflict simulation removes the contested seat and offers recovery.
- [x] Genre, language, format and cinema filters; loading, service-unavailable and retry examples; cancellation refund success/pending/failure states.
- [x] Promo code has valid and invalid feedback; total recalculates.
- [x] Payment success, failure, pending and unknown/timeout states are represented without payment data entry.
- [x] Booking detail, cancellation confirmation, refund status, profile preferences and support case creation are interactive.
- [x] Admin views cover catalogue, venue/screen, schedule, pricing, promotion, booking, payment/refund, support, reporting, users/roles, audit and settings.
- [x] Semantic labels, visible focus, responsive breakpoints, and reduced-motion handling are included.
- [x] Edge browser checks exercised booking/payment/refund/support/admin paths and keyboard seat select/deselect; widths 320, 390, 768, 1024 and 1440 px showed no horizontal page overflow. No JavaScript errors or failed local/remote requests were observed in the completed browser runs.
- [ ] Formal WCAG 2.2 AA audit, cross-browser/device matrix, automated accessibility scan, real service-level tests, and backend security/financial acceptance remain outside this frontend-only prototype.
