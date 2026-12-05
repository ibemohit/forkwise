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

## Contract Mismatches (FoodProvider vs Swiggy tools)

### Missing FoodProvider methods (no Swiggy tool mapping)
- `get_addresses` → maps to `get_addresses` ✓
- `search_restaurants` → maps to `search_restaurants` ✓
- `search_menu` → maps to `search_menu` ✓
- `get_menu` → maps to `get_restaurant_menu` ✓
- `get_cart` → maps to `get_food_cart` ✓
- `update_cart` → maps to `update_food_cart` ✓
- `get_orders` → maps to `get_food_orders` ✓
- `track_order` → maps to `track_food_order` ✓
- `place_order` → maps to `place_food_order` ✓
- No contract method for: `create_address`, `delete_address`, `flush_food_cart`, `fetch_food_coupons`, `apply_food_coupon`, `get_food_order_details`, `get_food_delivery_status`, `report_error`, `get_payment_options`, `check_payment_status`, `confirm_order`

### Payment methods
- FoodProvider contract: `payment_methods: list[str]` in `ProviderCapabilities`. Swiggy tools expose `get_payment_options` (live list) and `place_food_order` accepts `paymentMethod` string (e.g. "UPI", "Cash"). The contract has no `payment_method` field on `Order` or `OrderConfirmation` — only `payment_status: str = "not_paid"`.

### Money type
- FoodProvider contract uses `Decimal` (via `Money` type in models). Swiggy tool schemas use `number` (JSON) for amounts (cartAmount, etc.). No explicit currency field in tool params. Contract uses `currency: str` on Order.

### Cart cap
- FoodProvider contract: `max_cart_value` in `ProviderCapabilities`. Swiggy tool schemas do not express any cart total cap or minimum order value.

### Missing fields in contract
- `Order` model has no `paasId`, `transactionId`, `paymentMethod` fields (needed for UPI flow).
- `Cart` model has no `restaurantName` (needed for cart widget display per get_food_cart description).
- No `Coupon` model for fetch_food_coupons/apply_food_coupon.
- No `DeliveryStatus` model for get_food_delivery_status.
- `OrderStatus` / tracking not covered by get_food_delivery_status (widget-only, separate from track_food_order).
