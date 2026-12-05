# Swiggy MCP Capability Mapping

Generated from `docs/swiggy_tools.json` (local, git-ignored). 20 tools.

## Tool Catalogue

| # | Tool | Purpose | Required Params | Optional Params | Category | FoodProvider Method |
|---|------|---------|-----------------|-----------------|----------|---------------------|
| 1 | get_addresses | Get saved delivery addresses in recommended display order | (none) | page (number), pageSize (number), explicitAddressId (string), selectedAddressId (string), latitude (number), longitude (number) | read-only | get_addresses |
| 2 | create_address | Create a new delivery address | fullAddress, addressLine, addressLine2, city, postalCode, addressCategory, userName, userPhone | locality, latitude, longitude, addressTag, receiverName, receiverPhone | state-changing | none (no create_address in contract) |
| 3 | delete_address | Delete a saved delivery address | addressId (string) | (none) | state-changing | none |
| 4 | search_restaurants | Search restaurants for delivery by query + location | query (string) | addressId (string), latitude (number), longitude (number), offset (number) | read-only | search_restaurants |
| 5 | search_menu | Search dishes across restaurants | query (string) | addressId, latitude, longitude, restaurantIdOfAddedItem (string), vegFilter (0/1), offset (number) | read-only | search_menu |
| 6 | get_restaurant_menu | Fetch a restaurant's full menu (paginated by category) | restaurantId (string) | addressId, latitude, longitude, page (number), pageSize (number) | read-only | get_menu |
| 7 | get_food_cart | Get current cart contents with delivery charges | addressId (string) | restaurantName (string) | read-only | get_cart |
| 8 | update_food_cart | Add/update items in cart (variants, addons, quantity) | restaurantId (string), cartItems (array) | addressId, latitude, longitude, restaurantName, cutleryOptIn (boolean) | state-changing | update_cart |
| 9 | flush_food_cart | Clear all items from cart | (none) | (none) | state-changing | none (no clear_cart in contract) |
| 10 | place_food_order | Place order (payment method, address, optional UPI QR) | addressId (string) | paymentMethod (string), intentApp (string), generateUPIQR (boolean), noteToRestaurant (string) | commits order | place_order |
| 11 | fetch_food_coupons | List applicable coupons for a cart/restaurant | restaurantId (string), addressId (string) | couponCode (string) | read-only | none |
| 12 | apply_food_coupon | Apply a coupon code to cart | couponCode (string), addressId (string) | cartId (string) | state-changing | none |
| 13 | get_food_orders | Fetch order history (active or all) | addressId (string) | activeOnly (boolean), orderCount (number) | read-only | get_orders |
| 14 | get_food_order_details | Get details of a specific order | orderId (string) | (none) | read-only | none (no get_order_details in contract) |
| 15 | track_food_order | Track order status / delivery progress | (none) | orderId (string) | read-only | track_order |
| 16 | get_food_delivery_status | Live delivery ETA (widget-only, not conversational) | orderId (string) | (none) | read-only | none |
| 17 | report_error | Generate error report (mailto link + summary) | tool (string), errorMessage (string) | domain (string), flowDescription (string), toolContext (object), userNotes (string) | read-only | none |
| 18 | get_payment_options | Fetch live payment methods for current cart | (none) | cartAmount (number, deprecated), addressId (string) | read-only | none (no get_payment_options in contract) |
| 19 | check_payment_status | Poll UPI payment status; settles order on final status | paasId (string) | orderId (string), addressId (string), cartId (string), lat (number), lng (number), finalize (boolean) | state-changing | none (no check_payment_status in contract) |
| 20 | confirm_order | Confirm UPI order after payment (PENDING_PAYMENT → PLACED) | orderId (string) | transactionId (string), paasId (string), addressId (string), cartId (string), lat (number), lng (number) | state-changing | none |

## Questions (answered from schemas only)

### 1. Payment flow

Payment is **not COD-only**. There is an online UPI payment step.

- `get_payment_options`: "Fetch live payment options for the current cart. The live list will not include UPI methods if the user isn't yet eligible for UPI payments, or if UPI is temporarily unavailable for this business line." Returns available payment methods (e.g. UPI, Cash).
- `place_food_order`: accepts `paymentMethod` ("The payment method the user selected (e.g. "UPI" or "Cash")"). For UPI-eligible users this is REQUIRED. Also accepts `generateUPIQR` (boolean) and `intentApp` (string, UPI app package name).
- `check_payment_status`: "Check status of an in-flight UPI payment. On a final status it also tries to settle the order: SUCCESS confirms it, FAILED marks it failed. PENDING changes nothing." Takes `paasId` (payment transaction ID from place-order response).
- `confirm_order`: "Confirm a UPI order after payment, moving it from PENDING_PAYMENT to PLACED. Usually not needed: check_payment_status and the payment widget confirm automatically."

**Order of calls:** `place_food_order` → (UPI payment via app/QR) → `check_payment_status` (polls) → optionally `confirm_order` if check_payment_status indicates it's needed.

### 2. Cart total cap or minimum

No explicit cart total cap or minimum is expressed in the tool schemas. The `update_food_cart` schema describes `quantity` as "Quantity of this item" with no min/max. `search_restaurants` has `offset` max 10000. No `maxCartValue`, `minOrderValue`, or similar field appears in any schema. The FoodProvider contract in `app/providers/base.py` has `max_cart_value` validation, but the Swiggy tool schemas do not advertise a cap.

### 3. Pagination and resolution in get_addresses

- **pagination:** The response includes a `pagination` dict field (type: dict). The request accepts `page` (1-based, default 1) and `pageSize` (default 10, max 10).
- **resolution:** The response includes a `resolution` dict field (type: dict). The description says: "For eligible users, ..." (truncated). The request accepts `latitude`/`longitude` (current location) and `explicitAddressId`/`selectedAddressId` for address continuity. Resolution likely refers to address resolution/geocoding of the current location.

### 4. ID formats

- **addressId:** string, pattern `^[A-Za-z0-9_-]+$`, minLength 1, maxLength 64. Used by: search_restaurants, search_menu, get_restaurant_menu, get_food_cart, update_food_cart, fetch_food_coupons, apply_food_coupon, get_food_orders, get_payment_options, place_food_order, check_payment_status (optional), confirm_order (optional).
- **restaurantId:** string. Used by: get_restaurant_menu, update_food_cart, fetch_food_coupons. Obtained from search_restaurants/search_menu results.
- **orderId:** string. Used by: get_food_order_details, track_food_order, get_food_delivery_status, check_payment_status (optional), confirm_order (optional).
- **cartId:** string. Used by: apply_food_coupon (optional), check_payment_status (optional), confirm_order (optional).
- **paasId:** string (payment transaction ID). Used by: check_payment_status (required).

### 5. report_error

Sends an error report to the Swiggy MCP team. Parameters: `tool` (tool name that errored), `errorMessage` (the error message), optional `domain` (e.g. "food", "im"), `flowDescription`, `toolContext` (object), `userNotes`. Returns a "pre-filled mailto: link and a human-readable summary." The user sends the email themselves.

## Contract Mismatches (cited from code)

### ProviderCapabilities (app/providers/base.py:13-17)
- `payment_methods: list[str]` — Swiggy exposes `get_payment_options` (tool #18) returning live payment methods; contract has no method to fetch them. `place_food_order` accepts `paymentMethod` string. Mismatch: no `get_payment_options` in FoodProvider.
- `max_cart_total: Money | None` (app/providers/base.py:15) — Swiggy tool schemas do not express any cart cap. Unverified whether Swiggy enforces one server-side.
- `supports_coupons: bool` (app/providers/base.py:16) — Swiggy has `fetch_food_coupons` and `apply_food_coupon` tools. Contract has no coupon methods.
- `supports_cancellation: bool` (app/providers/base.py:17) — No Swiggy cancellation tool exists in the catalogue.

### Order (app/providers/models.py:95-99)
- `Order` has only `provider`, `id`, `status`, `cart`. No `payment_status`, `currency`, `paasId`, `transactionId`, or `paymentMethod` fields. Swiggy's `place_food_order` returns payment transaction IDs and `check_payment_status`/`confirm_order` require them.
- `OrderStatus` enum (app/providers/models.py:12-19) has PLACED, CONFIRMED, PREPARING, OUT_FOR_DELIVERY, DELIVERED, CANCELLED. Missing PENDING_PAYMENT (needed for UPI flow per confirm_order description).

### OrderConfirmation (app/providers/models.py:101-105)
- Already has `payment_method: str` (app/providers/models.py:105). base.py validates it against capabilities.payment_methods (base.py:72-76). ✓ Match.

### Cart (app/providers/models.py:88-93)
- `Cart` has `provider`, `restaurant_id`, `address_id`, `lines`, `breakdown`, `total`. Swiggy's `get_food_cart` returns a cart widget that needs `restaurantName` (per description: "Pass this so the cart widget can display the restaurant name"). No `restaurant_name` field on Cart.

### Money type (app/providers/models.py:8)
- `Money = Decimal` (rupees, not paise). Swiggy tool schemas use `number` (JSON) for amounts. No explicit currency in tool params. Contract uses `currency: str` on... actually no currency field exists on Cart or Order in models.py.

### Missing contract methods
- No `get_order_details`, `get_food_delivery_status`, `get_payment_options`, `check_payment_status`, `confirm_order`, `fetch_coupons`, `apply_coupon`, `create_address`, `delete_address`, `flush_cart`, `report_error` in FoodProvider.

## Questions (answered from schemas only)

### 1. Payment flow

Payment is **not COD-only**. There is an online UPI payment step.

- `get_payment_options`: "Fetch live payment options for the current cart. The live list will not include UPI methods if the user isn't yet eligible for UPI payments, or if UPI is temporarily unavailable for this business line." Returns available payment methods (e.g. UPI, Cash). Optional `cartAmount` (deprecated), `addressId`.
- `place_food_order`: accepts `paymentMethod` ("The payment method the user selected (e.g. "UPI" or "Cash")"). For UPI-eligible users this is REQUIRED. Also accepts `intentApp` (UPI app package name), `generateUPIQR` (boolean), `noteToRestaurant`.
- `check_payment_status`: "Check status of an in-flight UPI payment. On a final status it also tries to settle the order: SUCCESS confirms it, FAILED marks it failed. PENDING changes nothing." Takes `paasId` (payment transaction ID from place-order response).
- `confirm_order`: "Confirm a UPI order after payment, moving it from PENDING_PAYMENT to PLACED. Usually not needed: check_payment_status and the payment widget confirm automatically. Call it when check_payment_status's..."

**Order of calls:** `place_food_order` → (UPI payment via app/QR) → `check_payment_status` (polls) → optionally `confirm_order` if check_payment_status indicates it's needed.

### 2. Cart total cap or minimum

No explicit cart total cap or minimum is expressed in any tool schema. However, **absence of a cap in the schemas does not prove there is none** — Swiggy may enforce limits server-side. Marked: **unverified**.

### 3. Pagination and resolution in get_addresses

From the tool description (verbatim):

> 📄 PAGINATION: Results are returned one page at a time (10 addresses per page). The response includes a "pagination" object ({ page, pageSize, total, totalPages, hasMore }). If hasMore is true and the user has not found the address they want, call this tool again with the next page number (e.g. page=2) to fetch more.

> 📍 RESOLUTION WORKFLOW:
> 1. If exactly one saved address exists, defaultAddressId is unambiguous and may be used without asking for confirmation; briefly tell the user which address is being used.
> 2. If multiple saved addresses exist with resolutionSource=ranked_saved_address, defaultAddressId is only the suggested/preselected first result. Show the sorted addresses and ask the user to confirm it or select another address. Do not call downstream tools yet.
> 3. If resolutionSource=explicit_user_address or user_selected_address, defaultAddressId represents a user choice and may be used unless the user now requests another address. Explicit intent wins over an earlier selection; ARS and updated_at only control ordering for multiple unconfirmed addresses.
> 4. Only if data.pagination.total === 0, inform the user that they need to add an address first. An empty page with a non-zero total means the requested page is out of range.

The schema does not define what `resolution` contains beyond these description lines. The response field `resolution` (type: dict) is not documented in the input schema.

### 4. ID formats

- **addressId:** string, pattern `^[A-Za-z0-9_-]+$`, minLength 1, maxLength 64. Used by: search_restaurants, search_menu, get_restaurant_menu, get_food_cart, update_food_cart, fetch_food_coupons, apply_food_coupon, get_food_orders, get_payment_options, place_food_order, check_payment_status (optional), confirm_order (optional).
- **restaurantId:** string. Used by: get_restaurant_menu, update_food_cart, fetch_food_coupons. Obtained from search_restaurants/search_menu results.
- **orderId:** string. Used by: get_food_order_details, track_food_order, get_food_delivery_status, check_payment_status (optional), confirm_order (optional).
- **cartId:** string. Used by: apply_food_coupon (optional), check_payment_status (optional), confirm_order (optional).
- **paasId:** string (payment transaction ID). Used by: check_payment_status (required).

### 5. report_error

`report_error` only builds a mailto link and a human-readable summary. It does **not** send anything itself. From the description: "Returns a pre-filled mailto: link and a human-readable summary. The user sends the email themselves."

## Tool Tiers

### Read-only (agent-callable)
get_addresses, search_restaurants, search_menu, get_restaurant_menu, get_food_cart, fetch_food_coupons, get_food_orders, get_food_order_details, track_food_order, get_food_delivery_status, get_payment_options

### Cart-mutating (backend only, never agent-direct)
update_food_cart, flush_food_cart, apply_food_coupon

### Order-committing (ORDERS_ENABLED + explicit confirmation only)
place_food_order, check_payment_status, confirm_order

### Never exposed to agent
create_address, delete_address, report_error, get_food_delivery_status

## Proposed Contract Changes (do NOT apply)

1. **Payment states including PENDING_PAYMENT** — driven by `confirm_order` ("moving it from PENDING_PAYMENT to PLACED") and `check_payment_status` ("SUCCESS confirms it, FAILED marks it failed"). Add `PENDING_PAYMENT` to `OrderStatus` enum (app/providers/models.py:12-19).
2. **Payment transaction ID** — `place_food_order` returns `paasId` and `orderId`; `check_payment_status` requires `paasId`; `confirm_order` requires `paasId` + `transactionId`. Add `paas_id: str | None` and `transaction_id: str | None` to `Order`.
3. **Payment method on Order** — `place_food_order` accepts `paymentMethod`. Add `payment_method: str | None` to `Order` (currently only on `OrderConfirmation`).
4. **Order details** — `get_food_order_details` takes `orderId`. Add `get_order_details(order_id: str) -> Order` to FoodProvider.
5. **Address pagination** — `get_addresses` returns `{page, pageSize, total, totalPages, hasMore}`. Contract `get_addresses() -> list[Address]` loses pagination. Consider returning a paginated wrapper.
6. **Coupons** — `fetch_food_coupons` and `apply_food_coupon`. Add `fetch_coupons(restaurant_id, address_id) -> list[Coupon]` and `apply_coupon(code, address_id, cart_id) -> Cart` to FoodProvider.
7. **Cart restaurant name** — `get_food_cart` accepts `restaurantName` for widget display. Add `restaurant_name: str | None` to `Cart`.
