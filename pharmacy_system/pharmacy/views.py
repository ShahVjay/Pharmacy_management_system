# from django.shortcuts import render

# Create your views here.
from itertools import count
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Q, Sum, Count
from django.utils import timezone
from datetime import date, timedelta
from django.db.models.functions import TruncMonth
from django.views.decorators.http import require_POST

from . import models
from django.db.models import F

from .models import Medicine, Sale, SaleItem, Purchase, PurchaseItem, Supplier, Notification
from .forms import MedicineForm, SaleForm, PurchaseForm, SupplierForm
import json
from django.db.models import F, Sum, ExpressionWrapper, FloatField


@login_required
def dashboard(request):
    # Get basic statistics
    total_medicines = Medicine.objects.count()
    low_stock_medicines = Medicine.objects.filter(quantity__lte=F('min_stock_level')).count()
    expired_medicines = Medicine.objects.filter(expiry_date__lt=date.today()).count()
    expiring_soon = Medicine.objects.filter(
        expiry_date__gte=date.today(),
        expiry_date__lte=date.today() + timedelta(days=30)
    ).count()
    
    # Recent sales
    recent_sales = Sale.objects.order_by('-created_at')[:15]
    
    # Low stock alerts
    low_stock_items = Medicine.objects.filter(quantity__lte=F('min_stock_level'))[:5]
    
    # Expiry alerts
    expiry_alerts = Medicine.objects.filter(
        expiry_date__lte=date.today() + timedelta(days=30)
    ).order_by('expiry_date')[:5]
    
    context = {
        'total_medicines': total_medicines,
        'low_stock_medicines': low_stock_medicines,
        'expired_medicines': expired_medicines,
        'expiring_soon': expiring_soon,
        'recent_sales': recent_sales,
        'low_stock_items': low_stock_items,
        'expiry_alerts': expiry_alerts,
    }
    return render(request, 'pharmacy/dashboard.html', context)

@login_required
def medicine_list(request):
    medicines = Medicine.objects.all().order_by('name')
    return render(request, 'pharmacy/medicine_list.html', {'medicines': medicines})

@login_required
def add_medicine(request):
    if request.method == 'POST':
        form = MedicineForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Medicine added successfully!')
            return redirect('medicine_list')
    else:
        form = MedicineForm()
    return render(request, 'pharmacy/add_medicine.html', {'form': form})

@login_required
def edit_medicine(request, pk):
    medicine = get_object_or_404(Medicine, pk=pk)
    if request.method == 'POST':
        form = MedicineForm(request.POST, instance=medicine)
        if form.is_valid():
            form.save()
            messages.success(request, 'Medicine updated successfully!')
            return redirect('medicine_list')
    else:
        form = MedicineForm(instance=medicine)
    return render(request, 'pharmacy/edit_medicine.html', {'form': form, 'medicine': medicine})

@login_required
def delete_medicine(request, pk):
    medicine = get_object_or_404(Medicine, pk=pk)
    if request.method == 'POST':
        medicine.delete()
        messages.success(request, 'Medicine deleted successfully!')
        return redirect('medicine_list')
    return render(request, 'pharmacy/delete_medicine.html', {'medicine': medicine})

@login_required
def search_medicines(request):
    query = request.GET.get('q', '')
    medicines = Medicine.objects.filter(
        Q(name__icontains=query) | Q(generic_name__icontains=query)
    ) if query else Medicine.objects.all()
    return render(request, 'pharmacy/medicine_list.html', {'medicines': medicines, 'query': query})

@login_required
def sale_list(request):
    sales = Sale.objects.all()
    today = timezone.localdate()
    month_start = today.replace(day=1)

    # Filtering
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    customer = request.GET.get('customer')

    filters = Q()
    if start_date:
        filters &= Q(sale_date__gte=start_date)
    if end_date:
        filters &= Q(sale_date__lte=end_date)
    if customer:
        filters &= Q(customer_name__icontains=customer)

    filtered_sales = sales.filter(filters).order_by('-id')

    # Statistics
    todays_sales_total = sales.filter(sale_date=today).aggregate(total=Sum('total_amount'))['total'] or 0
    this_month_sales_total = sales.filter(sale_date__gte=month_start, sale_date__lte=today).aggregate(total=Sum('total_amount'))['total'] or 0

    context = {
        'sales': filtered_sales,
        'todays_sales_total': todays_sales_total,
        'customer_name': customer or '',
        'this_month_sales_total': this_month_sales_total,
    }
    return render(request, 'pharmacy/sale_list.html', context)

@login_required
def new_sale(request):
    if request.method == 'POST':
        customer_name = request.POST.get('customer_name', '')
        customer_phone = request.POST.get('customer_phone', '')
        
        # Create sale
        sale = Sale.objects.create(
            customer_name=customer_name,
            customer_phone=customer_phone,
            created_by=request.user
        )
        
        # Process sale items
        medicine_ids = request.POST.getlist('medicine_id')
        quantities = request.POST.getlist('quantity')
        
        total_amount = 0
        for i, medicine_id in enumerate(medicine_ids):
            if medicine_id and quantities[i]:
                medicine = Medicine.objects.get(id=medicine_id)
                quantity = int(quantities[i])
                
                if medicine.quantity >= quantity:
                    # Create sale item
                    sale_item = SaleItem.objects.create(
                        sale=sale,
                        medicine=medicine,
                        quantity=quantity,
                        unit_price=medicine.unit_price
                    )
                    
                    # Update medicine stock
                    medicine.quantity -= quantity
                    medicine.save()
                    
                    total_amount += sale_item.total_price
                else:
                    messages.error(request, f'Insufficient stock for {medicine.name}')
                    sale.delete()
                    return redirect('new_sale')
        
        sale.total_amount = total_amount
        sale.save()
        
        messages.success(request, 'Sale completed successfully!')
        return redirect('sale_list')
    
    medicines = Medicine.objects.filter(quantity__gt=0)
    return render(request, 'pharmacy/new_sale.html', {'medicines': medicines})

@login_required
def view_sale(request, pk):
    sale = get_object_or_404(Sale, pk=pk)
    return render(request, 'pharmacy/view_sale.html', {'sale': sale})

@login_required
def purchase_list(request):
    purchases = Purchase.objects.all()
    suppliers = Supplier.objects.all()
    today = timezone.localdate()
    month_start = today.replace(day=1)

    # Filtering
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    supplier_id = request.GET.get('supplier')

    filters = Q()
    if start_date:
        filters &= Q(purchase_date__gte=start_date)
    if end_date:
        filters &= Q(purchase_date__lte=end_date)
    if supplier_id:
        filters &= Q(supplier_id=supplier_id)

    filtered_purchases = purchases.filter(filters).order_by('-id')

    # Statistics
    monthly_purchases = purchases.filter(purchase_date__gte=month_start, purchase_date__lte=today).aggregate(total=Sum('total_amount'))['total'] or 0
    suppliers_count = suppliers.count()

    context = {
        'purchases': filtered_purchases,
        'suppliers': suppliers,
        'monthly_purchases': monthly_purchases,
        'suppliers_count': suppliers_count,
    }
    return render(request, 'pharmacy/purchase_list.html', context)

@login_required
def new_purchase(request):
    if request.method == 'POST':
        supplier_id = request.POST.get('supplier')
        supplier = Supplier.objects.get(id=supplier_id)
        
        # Create purchase
        purchase = Purchase.objects.create(
            supplier=supplier,
            created_by=request.user
        )
        
        # Process purchase items
        medicine_ids = request.POST.getlist('medicine_id')
        quantities = request.POST.getlist('quantity')
        unit_prices = request.POST.getlist('unit_price')
        
        total_amount = 0
        for i, medicine_id in enumerate(medicine_ids):
            if medicine_id and quantities[i] and unit_prices[i]:
                medicine = Medicine.objects.get(id=medicine_id)
                quantity = int(quantities[i])
                unit_price = float(unit_prices[i])
                
                # Create purchase item
                purchase_item = PurchaseItem.objects.create(
                    purchase=purchase,
                    medicine=medicine,
                    quantity=quantity,
                    unit_price=unit_price
                )
                
                # Update medicine stock and price
                medicine.quantity += quantity
                medicine.unit_price = unit_price
                medicine.save()
                
                total_amount += purchase_item.total_price
        
        purchase.total_amount = total_amount
        purchase.save()
        
        messages.success(request, 'Purchase recorded successfully!')
        return redirect('purchase_list')
    
    suppliers = Supplier.objects.all()
    medicines = Medicine.objects.all()
    return render(request, 'pharmacy/new_purchase.html', {'suppliers': suppliers, 'medicines': medicines})

@login_required
def view_purchase(request, pk):
    purchase = get_object_or_404(Purchase, pk=pk)
    return render(request, 'pharmacy/view_purchase.html', {'purchase': purchase})

@login_required
def supplier_list(request):
    suppliers = Supplier.objects.all()

    

    # Filtering
    search = request.GET.get('search', '')
    sort = request.GET.get('sort', 'name')

    filters = Q()
    if search:
        filters &= Q(name__icontains=search) | Q(contact_person__icontains=search)

    suppliers = suppliers.filter(filters)

    # Sorting
    if sort == 'name':
        suppliers = suppliers.order_by('name')
    else:
        suppliers = suppliers.order_by('-created_at')

    suppliers = Supplier.objects.annotate(
        total_orders=Count('purchase'),
        total_value=Sum('purchase__total_amount')
    )
    # Statistics
    total_suppliers = Supplier.objects.count()
    today = timezone.localdate()
    month_start = today.replace(day=1)
    monthly_orders = Purchase.objects.filter(purchase_date__gte=month_start, purchase_date__lte=today).count()
    monthly_value = Purchase.objects.filter(purchase_date__gte=month_start, purchase_date__lte=today).aggregate(total=Sum('total_amount'))['total'] or 0

    context = {
        'suppliers': suppliers,
        'total_suppliers': total_suppliers,
        'monthly_orders': monthly_orders,
        'monthly_value': monthly_value,
    }
    return render(request, 'pharmacy/supplier_list.html', context)

@login_required
def add_supplier(request):
    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Supplier added successfully!')
            return redirect('supplier_list')
    else:
        form = SupplierForm()
    return render(request, 'pharmacy/add_supplier.html', {'form': form})

@login_required
def edit_supplier(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == 'POST':
        form = SupplierForm(request.POST, instance=supplier)
        if form.is_valid():
            form.save()
            messages.success(request, 'Supplier updated successfully!')
            return redirect('supplier_list')
    else:
        form = SupplierForm(instance=supplier)
    return render(request, 'pharmacy/edit_supplier.html', {'form': form, 'supplier': supplier})

@login_required
def delete_supplier(request, pk):
    supplier = Supplier.objects.annotate(
        total_value=Sum('purchase__total_amount')
    ).get(pk=pk)
    if request.method == 'POST':
        supplier.delete()
        return redirect('supplier_list')
    return render(request, 'pharmacy/delete_supplier.html', {'supplier': supplier})

@login_required
def notifications(request):
    today = timezone.localdate()
    expired_medicines = Medicine.objects.filter(expiry_date__lt=today)
    expiring_30_days = Medicine.objects.filter(expiry_date__gte=today, expiry_date__lte=today + timezone.timedelta(days=30))

    for med in expired_medicines:
        med.days_expired = (today - med.expiry_date).days
        med.value_lost = med.unit_price * med.quantity
    for medd in expiring_30_days:
        medd.days_expired = (today - medd.expiry_date).days
        medd.value_lost = medd.unit_price * medd.quantity

    expired_count = expired_medicines.count()
    expiring_30_days_count = expiring_30_days.count()
    
    expired_value = expired_medicines.aggregate(
        total=Sum(ExpressionWrapper(F('unit_price') * F('quantity'), output_field=FloatField()))
    )['total'] or 0

    expiring_valuee = expiring_30_days.aggregate(
        total=Sum(ExpressionWrapper(F('unit_price') * F('quantity'), output_field=FloatField()))
    )['total'] or 0

    context = {
        'expired_medicines': expired_medicines,
        'expired_count': expired_count,
        'expiring_30_days': expiring_30_days,
        'expiring_30_days_count': expiring_30_days_count,
        'expired_value': expired_value,
        'expiring_valuee': expiring_valuee,
    }
    return render(request, 'pharmacy/notifications.html', context)

@require_POST
@login_required
def mark_as_read(request):
    medicine_id = request.POST.get('medicine_id')
    try:
        med = Medicine.objects.get(pk=medicine_id)
        # Example: set a field to mark as read (add this field to your model if not present)
        med.notification_read = True
        med.save()
        return JsonResponse({'success': True})
    except Medicine.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Medicine not found'})

@login_required
def reports(request):
    # Sales report
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    sales = Sale.objects.all()
    if start_date:
        sales = sales.filter(sale_date__gte=start_date)
    if end_date:
        sales = sales.filter(sale_date__lte=end_date)


    today = timezone.now().date()
    months = []
    for i in reversed(range(6)):
        month = (today.replace(day=1) - timedelta(days=30*i))
        months.append(month.strftime('%b %Y'))
    sales_by_month = (
        Sale.objects
        .filter(sale_date__gte=today.replace(day=1) - timedelta(days=30*5))
        .annotate(month=TruncMonth('sale_date'))
        .values('month')
        .annotate(total=Sum('total_amount'))
        .order_by('month')
    )
    purchases_by_month = (
        Purchase.objects
        .filter(purchase_date__gte=today.replace(day=1) - timedelta(days=30*5))
        .annotate(month=TruncMonth('purchase_date'))
        .values('month')
        .annotate(total=Sum('total_amount'))
        .order_by('month')
    )
    sales_dict = {x['month'].strftime('%b %Y'): float(x['total']) for x in sales_by_month}
    purchase_dict = {x['month'].strftime('%b %Y'): float(x['total']) for x in purchases_by_month}

    sales_monthly = [sales_dict.get(m, 0) for m in months]
    purchase_monthly = [purchase_dict.get(m, 0) for m in months]

    sales_trend = {
        'labels': months,
        'sales': sales_monthly,
        'purchase': purchase_monthly
    }

    
    category_values = (
        Medicine.objects
        .values('category')
        .annotate(
            total_value=Sum(ExpressionWrapper(F('unit_price') * F('quantity'), output_field=FloatField()))
        )
        .order_by('category')
    )
    category_labels = [c['category'] for c in category_values]
    category_data = [c['total_value'] for c in category_values]


    top_medicines = (
        Medicine.objects.annotate(sold=Sum('saleitem__quantity'))
        .order_by('-sold')[:10]
    )
    
    context = {
        'sales': sales,
        'sales_trend': sales_trend,
        'top_medicines': top_medicines,
        'category_labels': category_labels,
        'category_data': category_data,
    }
    return render(request, 'pharmacy/reports.html', context)

@login_required
def medicine_search_api(request):
    query = request.GET.get('q', '')
    medicines = Medicine.objects.filter(
        Q(name__icontains=query) | Q(generic_name__icontains=query)
    )[:10]
    
    results = []
    for medicine in medicines:
        results.append({
            'id': medicine.id,
            'name': medicine.name,
            'price': str(medicine.unit_price),
            'stock': medicine.quantity
        })
    
    return JsonResponse({'results': results})

