from flask import Flask, render_template, request, redirect, url_for, session, flash
from database import init_db, get_connection

app = Flask(__name__)
app.secret_key = "change-this-secret-key"


@app.before_request
def setup():
    init_db()


def get_cart():
    return session.get("cart", {})


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


@app.route("/")
def store():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()

    conn = get_connection()
    params = []
    query = "SELECT * FROM products WHERE 1=1"

    if search:
        query += " AND (name LIKE ? OR sku LIKE ? OR description LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    if category:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY id DESC"
    products = conn.execute(query, params).fetchall()
    categories = conn.execute("SELECT DISTINCT category FROM products ORDER BY category").fetchall()
    conn.close()

    cart = get_cart()
    cart_count = sum(cart.values())

    return render_template(
        "store.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category,
        cart_count=cart_count,
    )


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    conn = get_connection()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()

    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("store"))

    return render_template("product_detail.html", product=product)


@app.route("/cart")
def cart():
    cart_data = get_cart()
    conn = get_connection()

    items = []
    subtotal = 0

    for product_id, qty in cart_data.items():
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product:
            line_total = product["price"] * qty
            subtotal += line_total
            items.append({
                "product": product,
                "quantity": qty,
                "line_total": line_total
            })

    conn.close()
    return render_template("cart.html", items=items, subtotal=subtotal)


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    quantity = int(request.form.get("quantity", 1))

    conn = get_connection()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()

    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("store"))

    if product["stock"] <= 0:
        flash("Product is out of stock.", "error")
        return redirect(url_for("store"))

    cart = get_cart()
    key = str(product_id)
    cart[key] = cart.get(key, 0) + quantity

    if cart[key] > product["stock"]:
        cart[key] = product["stock"]

    save_cart(cart)
    flash("Product added to cart.", "success")
    return redirect(url_for("cart"))


@app.route("/update-cart/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    quantity = int(request.form.get("quantity", 1))
    cart = get_cart()
    key = str(product_id)

    if quantity <= 0:
        cart.pop(key, None)
    else:
        cart[key] = quantity

    save_cart(cart)
    return redirect(url_for("cart"))


@app.route("/remove-from-cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    save_cart(cart)
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart_data = get_cart()
    if not cart_data:
        flash("Your cart is empty.", "error")
        return redirect(url_for("store"))

    conn = get_connection()
    items = []
    total = 0

    for product_id, qty in cart_data.items():
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product:
            line_total = product["price"] * qty
            total += line_total
            items.append({"product": product, "quantity": qty, "line_total": line_total})

    if request.method == "POST":
        customer_name = request.form["customer_name"].strip()
        customer_email = request.form["customer_email"].strip()

        conn.execute(
            "INSERT INTO orders (customer_name, customer_email, total_amount) VALUES (?, ?, ?)",
            (customer_name, customer_email, total)
        )

        for item in items:
            conn.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (item["quantity"], item["product"]["id"])
            )

        conn.commit()
        conn.close()
        session["cart"] = {}
        flash("Order placed successfully. This is a demo checkout.", "success")
        return redirect(url_for("store"))

    conn.close()
    return render_template("checkout.html", items=items, total=total)


@app.route("/admin")
def admin_dashboard():
    conn = get_connection()
    products = conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    total_products = conn.execute("SELECT COUNT(*) AS total FROM products").fetchone()["total"]
    total_stock = conn.execute("SELECT SUM(stock) AS total FROM products").fetchone()["total"] or 0
    inventory_value = conn.execute("SELECT SUM(stock * price) AS value FROM products").fetchone()["value"] or 0
    total_orders = conn.execute("SELECT COUNT(*) AS total FROM orders").fetchone()["total"]
    conn.close()

    return render_template(
        "admin.html",
        products=products,
        total_products=total_products,
        total_stock=total_stock,
        inventory_value=inventory_value,
        total_orders=total_orders,
    )


@app.route("/admin/add", methods=["GET", "POST"])
def admin_add_product():
    if request.method == "POST":
        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO products (sku, name, category, price, stock, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                request.form["sku"].strip().upper(),
                request.form["name"].strip(),
                request.form["category"].strip(),
                float(request.form["price"]),
                int(request.form["stock"]),
                request.form["description"].strip()
            ))
            conn.commit()
            flash("Product added successfully.", "success")
        except Exception:
            flash("SKU already exists. Use a unique SKU.", "error")
        finally:
            conn.close()

        return redirect(url_for("admin_dashboard"))

    return render_template("product_form.html", product=None)


@app.route("/admin/edit/<int:product_id>", methods=["GET", "POST"])
def admin_edit_product(product_id):
    conn = get_connection()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()

    if not product:
        conn.close()
        flash("Product not found.", "error")
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        conn.execute("""
            UPDATE products
            SET sku = ?, name = ?, category = ?, price = ?, stock = ?, description = ?
            WHERE id = ?
        """, (
            request.form["sku"].strip().upper(),
            request.form["name"].strip(),
            request.form["category"].strip(),
            float(request.form["price"]),
            int(request.form["stock"]),
            request.form["description"].strip(),
            product_id
        ))
        conn.commit()
        conn.close()
        flash("Product updated successfully.", "success")
        return redirect(url_for("admin_dashboard"))

    conn.close()
    return render_template("product_form.html", product=product)


@app.route("/admin/delete/<int:product_id>", methods=["POST"])
def admin_delete_product(product_id):
    conn = get_connection()
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()
    flash("Product deleted successfully.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(debug=True)
